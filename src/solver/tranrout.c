//-----------------------------------------------------------------------------
//   tranrout.c
//
//   Project:  swmm5-transport (EPA SWMM 5.2.4 + KW/SF extension v1.3.1)
//   Version:  0.1
//   Date:     12/14/26
//   Author:   Claude (Anthropic) for Robert Dickinson; algorithm from the
//             SWMM 4.4H Transport block (ROUTE.FOR, TRANS.FOR, FIRST.FOR,
//             W.C. Huber, R.E. Dickinson, S.J. Nix, C.I. Moore and others)
//
//   FLOW_ROUTING TRANSPORT: the SWMM4 Transport block's conduit solution
//   inside SWMM5. It runs on the kinematic-wave machinery (one sweep,
//   upstream to downstream, the KW/SF extension's splits and loops), and
//   changes three things about a conduit step, each as ROUTE.FOR has it:
//
//   (1) Total-head slope iteration. Before each solve the full flow is
//       recomputed from the slope of the total head along the conduit,
//           WSLOPE = S0 + (y1 - y2)/L + (V1^2 - V2^2)/(2 g L),
//       never below S0, under-relaxed by 0.5 against the last value, up to
//       NITER = 4 passes a step (first pass on the start-of-step state,
//       later ones on the pass before). The full flow carries over from
//       step to step. Skipped for a conduit Transport flags supercritical,
//       (1.486/n) sqrt(S0/g) D^(1/6) 0.3 >= 1, and for a surcharged one.
//   (2) Capacity. A conduit takes inflow up to its maximum normal flow,
//       PSIMAX x full flow (1.076 for a circular pipe), with the inlet area
//       on the rising limb of Q(A). Above that the conduit is surcharged:
//       it takes exactly its slope-based full flow and runs full at its
//       inlet; the rest stays at the upstream node as surcharge storage
//       (Transport's SURGE2), unlimited, and is offered again next step.
//       Junctions therefore always store, whatever ALLOW_PONDING says.
//   (3) No-root rules. When the continuity equation has no root:
//       outflow forced above maximum -> inflow if above full, else full flow;
//       outflow forced below zero -> zero; otherwise -> last step's values.
//
//   The finite-difference continuity equation itself (weights 0.6/0.6) is
//   the same one SWMM5's kinwave.c solves; Transport is its ancestor.
//   Everything else (nodes, storage, dividers, pumps, regulators, controls,
//   quality, LID, RDII, output) is SWMM5's own kinematic-wave treatment.
//-----------------------------------------------------------------------------
#define _CRT_SECURE_NO_DEPRECATE

#include <math.h>
#include <string.h>
#include <stdio.h>
#include <stdlib.h>
#include "headers.h"
#include "findroot.h"

//-----------------------------------------------------------------------------
//  Constants (ROUTE.FOR and INTRAN.FOR defaults)
//-----------------------------------------------------------------------------
static const double WT      = 0.60;    // weight on time derivative
static const double WD      = 0.60;    // weight on space derivative
static const int    NITER   = 4;       // routing passes per step (B1 NITER default)
static const double EPSIL   = 0.0001;  // convergence of full flow (B2 EPSIL default)
static const double QMINRTE = 1.0e-5;  // cfs: below this a dry conduit stays dry
static const double GRAV2   = 64.4;    // 2 g, ft/s2, as ROUTE.FOR writes it

//-----------------------------------------------------------------------------
//  Shared variables
//-----------------------------------------------------------------------------
int     TransportMode = 0;             // 1 = FLOW_ROUTING TRANSPORT in effect
int     TransportFrom = 0;             // 1 keyword, 2 caller, 4 ;;KW_OPTIONS line
static int CallTransport = -1;         // caller's choice (-1 = not set)
static int PragmaTransport = -1;       // ;;KW_OPTIONS ROUTING=... (-1 = not set)

static double* QfStart  = NULL;        // per link: iterated full flow, start of step (cfs/barrel)
static double* QfCur    = NULL;        // per link: iterated full flow, latest pass
static char*   Super    = NULL;        // per link: Transport's supercritical flag
static double* PsiMax   = NULL;        // per link: max normal flow / full flow

// --- statistics
static double* StatMaxRatio = NULL;    // per link: max Qf/Qs over the run
static double* StatSumRatio = NULL;    // per link: sum of Qf/Qs over steps
static long*   StatSteps    = NULL;    // per link: wet steps
static long*   StatPasses   = NULL;    // per link: routing passes
static int*    StatMaxPass  = NULL;    // per link: most passes in a step
static long*   StatFull     = NULL;    // per link: steps surcharged
static long*   StatNoRoot   = NULL;    // per link: steps with no continuity root
static double* NodeSurTime  = NULL;    // per node: time with surcharge storage (sec)
static double* NodeSurPeak  = NULL;    // per node: peak surcharge storage (ft3)
static long    NoRootCount[3];         // above max, below zero, undetermined
static double  LastStats[9];           // summary kept after close

// --- shared with the continuity function
static double  C1, C2, Afull, Qf, Qs;
static TXsect* pXsect;
static double  Beta0;

//-----------------------------------------------------------------------------
//  Local functions
//-----------------------------------------------------------------------------
static double psi(double alpha);                       // Q/Qf at A/Afull = alpha
static void   evalCont(double a, double* f, double* df, void* p);
static int    solveCont(double* alpha, int dir);
static double inletArea(double qn);
static void   writeLine(const char* s) { report_writeLine(s); }

//=============================================================================
//  Settings
//=============================================================================
void tranrout_call(int on)       { CallTransport = on ? 1 : 0; }
void tranrout_pragma(int on)     { if ( CallTransport < 0 ) PragmaTransport = on ? 1 : 0; }
void tranrout_keyword(void)      { TransportMode = 1; TransportFrom |= 1; }

void tranrout_beginInput(void)
//  Before a project's input is read.
{
    TransportMode = 0;
    TransportFrom = 0;
    PragmaTransport = -1;
}

void tranrout_resolve(void)
//  After input: the keyword wins; else the caller; else the ;;KW_OPTIONS line.
//  Only a kinematic-wave project can be switched to Transport by the caller
//  or the comment line (FLOW_ROUTING TRANSPORT sets RouteModel to KW itself).
{
    if ( TransportFrom & 1 ) return;
    if ( RouteModel != KW ) { TransportMode = 0; return; }
    if ( CallTransport >= 0 )
    {
        TransportMode = CallTransport;
        if ( TransportMode ) TransportFrom |= 2;
    }
    else if ( PragmaTransport >= 0 )
    {
        TransportMode = PragmaTransport;
        if ( TransportMode ) TransportFrom |= 4;
    }
}

//=============================================================================
//  Initialization
//=============================================================================
static void computeStats(void);

int tranrout_init(void)
{
    int j, k, n = Nobjects[LINK], nn = Nobjects[NODE];
    tranrout_close();
    memset(LastStats, 0, sizeof(LastStats));
    if ( !TransportMode ) return 0;
    QfStart = (double*)calloc(n + 1, sizeof(double));
    QfCur   = (double*)calloc(n + 1, sizeof(double));
    Super   = (char*)  calloc(n + 1, sizeof(char));
    PsiMax  = (double*)calloc(n + 1, sizeof(double));
    StatMaxRatio = (double*)calloc(n + 1, sizeof(double));
    StatSumRatio = (double*)calloc(n + 1, sizeof(double));
    StatSteps    = (long*)  calloc(n + 1, sizeof(long));
    StatPasses   = (long*)  calloc(n + 1, sizeof(long));
    StatMaxPass  = (int*)   calloc(n + 1, sizeof(int));
    StatFull     = (long*)  calloc(n + 1, sizeof(long));
    StatNoRoot   = (long*)  calloc(n + 1, sizeof(long));
    NodeSurTime  = (double*)calloc(nn + 1, sizeof(double));
    NodeSurPeak  = (double*)calloc(nn + 1, sizeof(double));
    if ( !QfStart || !QfCur || !Super || !PsiMax || !StatMaxRatio || !StatSumRatio ||
         !StatSteps || !StatPasses || !StatMaxPass || !StatFull || !StatNoRoot ||
         !NodeSurTime || !NodeSurPeak )
    {
        report_writeErrorMsg(ERR_MEMORY, "");
        return ErrorCode;
    }
    NoRootCount[0] = NoRootCount[1] = NoRootCount[2] = 0;
    for ( j = 0; j < n; j++ )
    {
        if ( Link[j].type != CONDUIT || Link[j].xsect.type == DUMMY ) continue;
        k = Link[j].subIndex;
        QfStart[j] = QfCur[j] = Link[j].qFull;
        StatMaxRatio[j] = 1.0;

        // --- PSIMAX: largest Q/Qfull of the section (1 for open sections)
        PsiMax[j] = 1.0;
        if ( Link[j].xsect.sFull > 0.0 && Link[j].xsect.sMax > Link[j].xsect.sFull )
            PsiMax[j] = Link[j].xsect.sMax / Link[j].xsect.sFull;

        // --- FIRST.FOR: supercritical if (1.486/n) sqrt(S0/32.2) D^(1/6) 0.3 >= 1;
        //     Conduit.beta = 1.486 sqrt(S0) / n, D = full depth (ft)
        if ( Conduit[k].beta * pow(Link[j].xsect.yFull, 1.0/6.0) * 0.3 / sqrt(32.2) >= 1.0 )
            Super[j] = 1;
    }
    return 0;
}

void tranrout_close(void)
{
    if ( StatSteps ) computeStats();
    FREE(QfStart); FREE(QfCur); FREE(Super); FREE(PsiMax);
    FREE(StatMaxRatio); FREE(StatSumRatio); FREE(StatSteps); FREE(StatPasses);
    FREE(StatMaxPass); FREE(StatFull); FREE(StatNoRoot);
    FREE(NodeSurTime); FREE(NodeSurPeak);
}

//=============================================================================
//  Per step
//=============================================================================
void tranrout_beginStep(void)
//  Called before each routing step: every sweep of the step (a loop may need
//  several) starts from the full flows the last step ended with.
{
    int j;
    if ( !TransportMode || !QfStart ) return;
    for ( j = 0; j < Nobjects[LINK]; j++ ) QfStart[j] = QfCur[j];
}

void tranrout_endStep(double tStep)
//  Called after each routing step: surcharge-storage statistics.
{
    int i;
    double v;
    if ( !TransportMode || !NodeSurTime ) return;
    for ( i = 0; i < Nobjects[NODE]; i++ )
    {
        if ( Node[i].type == STORAGE || Node[i].type == OUTFALL ) continue;
        v = Node[i].newVolume - Node[i].fullVolume;
        if ( v > FUDGE )
        {
            NodeSurTime[i] += tStep;
            if ( v > NodeSurPeak[i] ) NodeSurPeak[i] = v;
        }
    }
}

int tranrout_canStore(int node)
//  Transport keeps a surcharged element's excess (SURGE2) whatever the ponding
//  settings: every junction stores.
{
    return TransportMode && Node[node].type != STORAGE && Node[node].type != OUTFALL;
}

//=============================================================================
//  The conduit step (ROUTE.FOR, KLASS 1 and 2)
//=============================================================================
int tranrout_execute(int j, double* qinflow, double* qoutflow, double tStep)
//
//  Input:   j = conduit link index
//           qinflow = flow offered at the upstream end (cfs, all barrels)
//           tStep = routing time step (sec)
//  Output:  qinflow = flow taken (cfs); qoutflow = outflow (cfs);
//           returns number of routing passes, or -1 to let kinwave.c
//           route the conduit (no slope or no full flow)
//
{
    int    k = Link[j].subIndex;
    int    barrels = Conduit[k].barrels;
    int    pass, kfull = 0, nPass = 0, rc = 1;
    double len = link_getLength(j);
    double S0 = Conduit[k].slope;
    double a11, a21, q11, q21;              // start of step: inlet/outlet area, flow (per barrel)
    double a12, a22 = 0.0, q12, q22 = 0.0;  // end of step
    double qOld, qNew, ws, dv, y1, y2, alpha, omega = 0.5, q3, dxdt;

    pXsect = &Link[j].xsect;
    Afull  = pXsect->aFull;
    Qs     = Link[j].qFull;
    Beta0  = Conduit[k].beta;
    // --- no slope, no full flow, or numbers that are not numbers (NaN, Inf):
    //     kinwave.c's own step, which reports ERROR 103 where it cannot solve
    if ( !QfStart || !(Qs > 0.0) || !(S0 > 0.0) || !(Afull > 0.0) || !(tStep > 0.0) ||
         !isfinite(Qs) || !isfinite(S0) || !isfinite(tStep) || !isfinite(*qinflow) ) return -1;

    a11 = Conduit[k].a1;  a21 = Conduit[k].a2;
    q11 = Conduit[k].q1;  q21 = Conduit[k].q2;
    q12 = (*qinflow) / barrels;
    Qf  = QfStart[j];

    // --- (2) surcharge (TRANS.FOR, after the upstream element): inflow above
    //     the maximum normal flow -> slope-based full flow, full at the inlet
    if ( q12 > PsiMax[j] * Qf )
    {
        kfull = 1;
        Qf  = Qs;
        q12 = Qs;
    }

    // --- a dry conduit stays dry (QMINRTE)
    if ( q12 <= 0.0 && q21 <= QMINRTE )
    {
        Conduit[k].q1 = 0.0; Conduit[k].a1 = 0.0;
        Conduit[k].q2 = 0.0; Conduit[k].a2 = 0.0;
        Conduit[k].fullState = 0;
        QfCur[j] = Qf;
        *qinflow = 0.0; *qoutflow = 0.0;
        return 1;
    }

    // --- evaporation and seepage losses (SWMM5), per barrel
    q3 = link_getLossRate(j, KW, q12, tStep);
    dxdt = len / tStep;
    a12 = a11; a22 = a21;

    for ( pass = 1; pass <= NITER; pass++ )
    {
        nPass++;
        // --- (1) total-head slope and iterated full flow
        if ( !kfull && !Super[j] )
        {
            double aU, aD, qU, qD, v1, v2;
            if ( pass == 1 ) { aU = a11; aD = a21; qU = q11; qD = q21; }
            else             { aU = a12; aD = a22; qU = q12; qD = q22; }
            y1 = (aU > 0.0) ? xsect_getYofA(pXsect, aU) : 0.0;
            y2 = (aD > 0.0) ? xsect_getYofA(pXsect, aD) : 0.0;
            v1 = (aU > 0.0001) ? qU / aU : 0.0;      // VEL.FOR
            v2 = (aD > 0.0001) ? qD / aD : 0.0;
            if ( v1 < 0.0 ) v1 = 0.0;
            if ( v2 < 0.0 ) v2 = 0.0;
            dv = (v1*v1 - v2*v2) / len / GRAV2;
            ws = S0 + (y1 - y2) / len + dv;
            if ( ws <= S0 ) ws = S0;
            qOld = Qf;
            qNew = Qs * sqrt(ws / S0);
            Qf = (1.0 - omega) * qOld + omega * qNew;
            if ( fabs(Qf - qOld) < EPSIL * Qf ) pass = NITER;   // converged: route once more, stop
        }
        else pass = NITER;

        // --- inlet area: full when surcharged, else on the rising limb of Q(A)
        if ( kfull ) a12 = Afull;
        else a12 = inletArea(q12 / Qf) * Afull;

        // --- continuity: psi(alpha) + C1 alpha + C2 = 0, normalized by Qf
        C1 = Afull / Qf * dxdt * WT / WD;
        C2 = (1.0 - WD) * q21 - (1.0 - WD) * q11 - WD * q12
           + dxdt * ((1.0 - WT) * a12 - (1.0 - WT) * a11 - WT * a21);
        C2 = (C2 + q3) / Qf / WD;
        if ( !isfinite(C1) || !isfinite(C2) )
        {
            report_writeErrorMsg(ERR_KINWAVE, Link[j].ID);
            return 1;
        }
        alpha = a21 / Afull;
        rc = solveCont(&alpha, (a12 > a11) ? 1 : -1);
        if ( rc > 0 )
        {
            a22 = alpha * Afull;
            q22 = psi(alpha) * Qf;
        }
        else
        {
            // --- (3) Transport's rules when there is no root
            StatNoRoot[j]++;
            if ( rc == -2 )
            {
                NoRootCount[0]++;
                if ( q12 > Qf ) { q22 = q12; a22 = a12; }
                else            { q22 = Qf;  a22 = Afull; }
            }
            else if ( rc == -3 )
            {
                NoRootCount[1]++;
                q22 = 0.0; a22 = 0.0;
            }
            else
            {
                NoRootCount[2]++;
                q22 = q21; a22 = a21;
            }
        }
    }
    QfCur[j] = Qf;
    {
        static const char* dbg = NULL; static int init = 0;
        if ( !init ) { dbg = getenv("TRDEBUG"); init = 1; }
        if ( dbg && strcmp(dbg, Link[j].ID) == 0 )
            fprintf(stderr, "%s t=%.0f qin=%.4f Qf=%.4f Qs=%.4f kfull=%d pass=%d a11=%.4f a12=%.4f a21=%.4f a22=%.4f q22=%.4f rc=%d\n",
                Link[j].ID, NewRoutingTime/1000.0, q12, Qf, Qs, kfull, nPass, a11/Afull, a12/Afull, a21/Afull, a22/Afull, q22, rc);
    }

    // --- statistics
    StatSteps[j]++;
    StatPasses[j] += nPass;
    if ( nPass > StatMaxPass[j] ) StatMaxPass[j] = nPass;
    StatSumRatio[j] += Qf / Qs;
    if ( Qf / Qs > StatMaxRatio[j] ) StatMaxRatio[j] = Qf / Qs;
    if ( kfull ) StatFull[j]++;

    // --- save new state
    Conduit[k].q1 = q12;  Conduit[k].a1 = a12;
    Conduit[k].q2 = q22;  Conduit[k].a2 = a22;
    Conduit[k].fullState = link_getFullState(a12, a22, Afull);
    *qinflow  = q12 * barrels;
    *qoutflow = q22 * barrels;
    return nPass;
}

//=============================================================================

double psi(double alpha)
//  Normalized flow Q/Qf at normalized area alpha. The shape of Q(A)/Qfull is
//  the section's alone; the head slope scales Qf, not the shape.
{
    if ( alpha <= 0.0 ) return 0.0;
    if ( alpha > 1.0 ) alpha = 1.0;
    return Beta0 * xsect_getSofA(pXsect, alpha * Afull) / Qs;
}

double inletArea(double qn)
//  Normalized inlet area for normalized inflow qn on the rising limb of the
//  Q-A curve (0 <= A <= A at maximum flow), as ROUTE.FOR's NEWTON finds it
//  from the last inlet area. At or above the maximum flow: that area.
//  (SWMM5's xsect_getAofS is not used: for a closed section above full flow
//  it can return the full area, the falling limb.)
{
    double aMax = xsect_getAmax(pXsect) / Afull, lo = 0.0, hi, mid;
    int i;
    if ( aMax > 1.0 ) aMax = 1.0;
    if ( qn <= 0.0 ) return 0.0;
    if ( qn < 1.0 ) return xsect_getAofS(pXsect, qn * Qs / Beta0) / Afull;   // below full: SWMM5's own inverse
    if ( qn >= psi(aMax) ) return aMax;
    hi = aMax;
    for ( i = 0; i < 60; i++ )
    {
        mid = 0.5 * (lo + hi);
        if ( psi(mid) < qn ) lo = mid; else hi = mid;
        if ( hi - lo < 1.0e-10 ) break;
    }
    return 0.5 * (lo + hi);
}

void evalCont(double a, double* f, double* df, void* p)
{
    *f  = psi(a) + C1 * a + C2;
    *df = Beta0 * Afull * xsect_getdSdA(pXsect, a * Afull) / Qs + C1;
}

static int rootIn(double lo, double hi, double* x)
//  Root of f in [lo, hi] given a sign change; Newton-Raphson safeguarded by
//  bisection (findroot_Newton).
{
    double flo = psi(lo) + C1 * lo + C2, fhi = psi(hi) + C1 * hi + C2, t;
    int n;
    if ( flo == 0.0 ) { *x = lo; return 1; }
    if ( fhi == 0.0 ) { *x = hi; return 1; }
    if ( flo * fhi > 0.0 ) return 0;
    if ( flo > fhi ) { t = lo; lo = hi; hi = t; }
    *x = 0.5 * (lo + hi);
    n = findroot_Newton(lo, hi, x, 1.0e-6, evalCont, NULL);
    return n > 0 ? n : 1;
}

int solveCont(double* alpha, int dir)
//  Root of f(a) = psi(a) + C1 a + C2 = 0 on [0, 1], chosen the way ROUTE.FOR
//  searches its tabulated Q-A curve: from the last step's outlet area
//  (*alpha on entry), first in the direction the inlet area moved (dir),
//  then the other way, taking the first crossing met. f rises on the rising
//  limb of Q(A) (0 to aMax), so it has at most one root there; a closed
//  section can add one more on the falling limb (aMax to 1). With both,
//  the search direction picks: the one met first from the last area.
//  Returns > 0 on success, -2 when there is no root and the outflow would
//  have to exceed the maximum (ROUTE.FOR: -C1*ALFMAX - C2 > PSIMAX), -3 when
//  it would have to be negative (C2 > 0), -1 otherwise.
{
    const double h = 0.01;                 // a cell, as the search walks (100 cells)
    double aMax = xsect_getAmax(pXsect) / Afull, r1 = -1.0, r2 = -1.0, a0 = *alpha;
    int n1 = 0, n2 = 0;
    if ( aMax > 1.0 || aMax <= 0.0 ) aMax = 1.0;
    n1 = rootIn(0.0, aMax, &r1);
    if ( aMax < 1.0 ) n2 = rootIn(aMax, 1.0, &r2);
    if ( n1 && n2 )
    {
        // --- both: the first met walking from a0 in dir, else the other way
        if ( dir > 0 ) *alpha = (r1 >= a0 - h) ? r1 : (r2 >= a0 - h ? r2 : r1);
        else           *alpha = (r2 <= a0 + h) ? r2 : (r1 <= a0 + h ? r1 : r2);
        if ( dir > 0 && r1 < a0 - h && r2 < a0 - h ) *alpha = r2;   // both below: nearest going down
        if ( dir < 0 && r1 > a0 + h && r2 > a0 + h ) *alpha = r1;   // both above: nearest going up
        return 1;
    }
    if ( n1 ) { *alpha = r1; return n1; }
    if ( n2 ) { *alpha = r2; return n2; }
    if ( -C1 * aMax - C2 > psi(aMax) ) return -2;
    if ( C2 > 0.0 ) return -3;
    return -1;
}

//=============================================================================
//  Report
static int countApprox(int* pumpHead, int* regs, int* outStage, int* gates, int* fmain, int* rules)
{
    int j, n = 0;
    *pumpHead = *regs = *outStage = *gates = *fmain = 0;
    for ( j = 0; j < Nobjects[LINK]; j++ )
    {
        if ( Link[j].type == PUMP )
        {
            int t = Pump[Link[j].subIndex].type;
            if ( t != TYPE1_PUMP && t != IDEAL_PUMP ) (*pumpHead)++;
        }
        else if ( Link[j].type == ORIFICE || Link[j].type == WEIR || Link[j].type == OUTLET ) (*regs)++;
        else if ( Link[j].type == CONDUIT && Link[j].xsect.type == FORCE_MAIN ) (*fmain)++;
        if ( Link[j].hasFlapGate ) (*gates)++;
    }
    for ( j = 0; j < Nobjects[NODE]; j++ )
        if ( Node[j].type == OUTFALL && Outfall[Node[j].subIndex].type != FREE_OUTFALL ) (*outStage)++;
    *rules = Nobjects[CONTROL];
    n = *pumpHead + *regs + *outStage + *gates + *fmain + *rules;
    return n;
}

void tranrout_writeHeader(void)
//  Written when routing opens: what Transport does here, and what it can only
//  approximate in this model.
{
    char line[300];
    int pumpHead, regs, outStage, gates, fmain, rules, nSuper = 0, j;
    if ( !TransportMode ) return;
    for ( j = 0; j < Nobjects[LINK]; j++ ) if ( Super && Super[j] ) nSuper++;
    writeLine("");
    writeLine("*******************************************");
    writeLine("TRANSPORT routing v0.1 (SWMM4 Transport block solution, tranrout.c)");
    writeLine("*******************************************");
    snprintf(line, sizeof(line), "Turned on by .............. %s%s%s",
        TransportFrom & 1 ? "FLOW_ROUTING TRANSPORT" : "",
        TransportFrom & 2 ? "the caller" : "",
        TransportFrom & 4 ? "the ;;KW_OPTIONS line" : "");
    writeLine(line);
    writeLine("Conduits ................... Transport: total-head slope iteration (NITER 4, EPSIL 0.0001),");
    writeLine("                             capacity up to maximum normal flow, then surcharge storage");
    snprintf(line, sizeof(line), "Supercritical conduits ..... %d  (Transport's flag: no head-slope iteration)", nSuper);
    writeLine(line);
    writeLine("Junctions .................. pass-through; a surcharged junction stores the excess (unlimited)");
    {
        static const char* modes[] = {"off (refused, as stock)", "HEAD", "CAPACITY", "AREA"};
        snprintf(line, sizeof(line), "Forks and loops ............ KW/SF extension: split %s, loops %s, adverse conduits %s",
            modes[KwSplitMode & 3], KwLoopMode ? "iterated" : "off (refused, as stock)",
            KwReverseMode ? "reversed" : "refused, as stock");
        writeLine(line);
    }
    writeLine("Everything else ............ SWMM5 kinematic wave: storage, dividers, pumps, regulators,");
    writeLine("                             controls, quality, LID, RDII, groundwater, output");
    if ( countApprox(&pumpHead, &regs, &outStage, &gates, &fmain, &rules) > 0 )
    {
        writeLine("Approximated, no water level in this solution:");
        if ( pumpHead ) { snprintf(line, sizeof(line), "  %d pumps with depth or head curves read the normal-flow depth at their inlet node", pumpHead); writeLine(line); }
        if ( regs )     { snprintf(line, sizeof(line), "  %d weirs, orifices or outlets discharge free, no tailwater", regs); writeLine(line); }
        if ( outStage ) { snprintf(line, sizeof(line), "  %d outfalls with a fixed, tidal, time-series or normal stage: stage ignored, no backwater", outStage); writeLine(line); }
        if ( gates )    { snprintf(line, sizeof(line), "  %d flap gates: nothing flows backwards anyway", gates); writeLine(line); }
        if ( fmain )    { snprintf(line, sizeof(line), "  %d force mains routed as gravity conduits at their slope", fmain); writeLine(line); }
        if ( rules )    { snprintf(line, sizeof(line), "  %d control rules read normal-flow depths, not water levels", rules); writeLine(line); }
    }
    writeLine("Not modelled: backwater, reverse flow, pressurized surcharge (use DYNWAVE)");
}

void tranrout_writeSummary(void)
//  Written when routing closes.
{
    char line[300];
    int j, n;
    double uv = UCF(VOLUME), ft = UCF(FLOW);
    if ( !TransportMode || !StatSteps ) return;
    writeLine("");
    writeLine("  ***********************************");
    writeLine("  TRANSPORT Conduit Summary (tranrout.c)");
    writeLine("  ***********************************");
    writeLine("  Max/mean Qf/Qs: the iterated full flow over the slope-based full flow.");
    writeLine("  ");
    writeLine("  ----------------------------------------------------------------------------------------");
    writeLine("                           Wet      Mean      Max     Max  Max Qf/  Mean Qf/  Steps  No-root");
    writeLine("  Conduit                steps    passes   passes   Qs(*)       Qs        Qs   full    steps");
    writeLine("  ----------------------------------------------------------------------------------------");
    for ( j = 0; j < Nobjects[LINK]; j++ )
    {
        if ( Link[j].type != CONDUIT || Link[j].xsect.type == DUMMY ) continue;
        if ( StatSteps[j] == 0 ) continue;
        snprintf(line, sizeof(line), "  %-20s %7ld %9.2f %8d %7.3f %8.4f %9.4f %6ld %8ld%s",
            Link[j].ID, StatSteps[j], (double)StatPasses[j] / StatSteps[j], StatMaxPass[j],
            Link[j].qFull * ft, StatMaxRatio[j], StatSumRatio[j] / StatSteps[j],
            StatFull[j], StatNoRoot[j], Super[j] ? "  SC" : "");
        writeLine(line);
    }
    writeLine("  (*) slope-based full flow per barrel, flow units; SC = Transport supercritical flag");
    snprintf(line, sizeof(line), "  No-root steps: outflow above maximum %ld, below zero %ld, other %ld",
        NoRootCount[0], NoRootCount[1], NoRootCount[2]);
    writeLine(line);
    n = 0;
    for ( j = 0; j < Nobjects[NODE]; j++ ) if ( NodeSurTime[j] > 0.0 ) n++;
    writeLine("");
    writeLine("  ***********************************");
    writeLine("  TRANSPORT Surcharge Storage Summary");
    writeLine("  ***********************************");
    if ( n == 0 ) { writeLine("  No junction stored surcharge."); return; }
    writeLine("  ------------------------------------------------");
    writeLine("                           Hours     Peak stored");
    snprintf(line, sizeof(line), "  Node                 surcharged   volume (%s)", UnitSystem == US ? "ft3" : "m3");
    writeLine(line);
    writeLine("  ------------------------------------------------");
    for ( j = 0; j < Nobjects[NODE]; j++ )
    {
        if ( NodeSurTime[j] <= 0.0 ) continue;
        snprintf(line, sizeof(line), "  %-20s %10.2f %14.1f", Node[j].ID, NodeSurTime[j] / 3600.0,
                 NodeSurPeak[j] * uv);
        writeLine(line);
    }
    (void)uv;
}

static void computeStats(void)
//  LastStats: [0] mode, [1] conduits wet, [2] mean passes, [3] max Qf/Qs,
//  [4] surcharged nodes, [5] peak stored ft3 (largest node), [6..8] no-root counts
{
    int j;
    long steps = 0, passes = 0, wet = 0;
    double mx = 1.0, pk = 0.0, sur = 0.0;
    memset(LastStats, 0, sizeof(LastStats));
    LastStats[0] = TransportMode;
    if ( !StatSteps ) return;
    for ( j = 0; j < Nobjects[LINK]; j++ )
    {
        if ( StatSteps[j] > 0 ) wet++;
        steps += StatSteps[j]; passes += StatPasses[j];
        if ( StatMaxRatio[j] > mx ) mx = StatMaxRatio[j];
    }
    for ( j = 0; j < Nobjects[NODE]; j++ )
    {
        if ( NodeSurTime[j] > 0.0 ) sur++;
        if ( NodeSurPeak[j] > pk ) pk = NodeSurPeak[j];
    }
    LastStats[1] = wet;
    LastStats[2] = steps ? (double)passes / steps : 0.0;
    LastStats[3] = mx;
    LastStats[4] = sur;
    LastStats[5] = pk;
    LastStats[6] = NoRootCount[0];
    LastStats[7] = NoRootCount[1];
    LastStats[8] = NoRootCount[2];
}

void tranrout_getStats(double* v, int n)
//  After the run (see swmm_getTransportStats).
{
    int i;
    for ( i = 0; i < n; i++ ) v[i] = i < 9 ? LastStats[i] : 0.0;
}

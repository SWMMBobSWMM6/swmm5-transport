//-----------------------------------------------------------------------------
//   kwmod.c
//
//   Kinematic Wave / Steady Flow extensions for EPA SWMM 5.2.4:
//     (1) node bifurcations: a junction may have several conduit outlets;
//         its outflow is allocated among them once per sweep
//     (2) directed loops: links that close a cycle are routed with a
//         per-time-step fixed-point iteration (see flowrout.c)
//     (3) regulators leaving a junction (v1.2): a junction whose outlets
//         include weirs, orifices or outlets is allocated by one common water
//         level, each regulator taking what SWMM5's own equation gives at
//         that level (instead of ERROR 139, and ERROR 133 when it forks)
//     (4) adverse conduits (v1.2, opt-in): reversed the way link.c already
//         reverses them for dynamic wave (instead of ERROR 115)
//
//     (5) v1.3 options, each opt-in through a bit of KwFeatures (funcs.h KWF_*):
//         inlet control and the section-factor envelope in the common level,
//         offset-aware AREA, DUMMY outlets at a split junction, a screening mode
//         for short or outfall-bound adverse conduits, loop sweeps that re-route
//         only what the loop can reach, hydraulically weighted loop cuts, Aitken
//         relaxation, a mass-consistent kinematic-wave inflow limit, conduit
//         storage reported with the solver's own weights, and an adverse-head
//         check around loops
//     (6) settings may come from a comment line in [OPTIONS] that stock EPA
//         SWMM ignores:  ;;KW_OPTIONS SPLIT=HEAD LOOP=ON FEATURES=INLET,...
//         A value set by the caller (swmm_setKwOptions and friends) wins.
//
//   All features are OFF by default (KwSplitMode = KwLoopMode = KwReverseMode
//   = KwFeatures = 0), in which case the engine behaves exactly like stock
//   5.2.4 (ERROR 133, 131, 139 and 115).
//
//   Split modes:
//     0 STOCK     ERROR 133 at any junction with more than one outlet
//     1 HEAD      common allocation head: find y with sum_k Q_k(y) = Q, where
//                 Q_k(y) = min(cap_k, barrels*beta*S(A(y - offset_k)))
//     2 CAPACITY  proportional to cap_k = barrels*min(qFull, qLimit)
//     3 AREA      proportional to barrels * upstream flow area of the previous
//                 step (falls back to CAPACITY when every area is zero)
//   Every mode caps each branch at cap_k; inflow beyond sum(cap_k) stays at
//   the node, exactly as the KW/SF conduit solvers already clip it.
//   A junction with a regulator outlet uses the common level in every mode:
//   a weir or orifice has neither a full-flow capacity nor a KW flow area.
//-----------------------------------------------------------------------------
#define _CRT_SECURE_NO_DEPRECATE
#include <stdlib.h>
#include <string.h>
#include <math.h>
#include <ctype.h>
#include "headers.h"

int     KwSplitMode = 0;          // 0 stock, 1 head, 2 capacity, 3 area
int     KwLoopMode  = 0;          // 0 stock (ERROR 131), 1 iterate
int     KwReverseMode = 0;        // 0 stock (ERROR 115), 1 reverse adverse conduits
int     KwFeatures  = 0;          // v1.3 option bits (KWF_* in funcs.h)
double  KwFlatLength = 10.0;      // flat mode: adverse conduits this short pass through
                                  // (model length units: ft or m)
double  KwFlatSlope  = 0.001;     // flat mode: grade given to the other adverse ones
int     KwFromPragma = 0;         // bits: 1 split, 2 loop, 4 reverse, 8 features, 16 flat
char    KwPragmaBad[64] = "";     // first word of a ;;KW_OPTIONS line not understood

// --- what the caller set (-1 = not set, so a ;;KW_OPTIONS line may set it)
static int    CallSplit = -1, CallLoop = -1, CallReverse = -1, CallFeatures = -1;
static double CallFlatLength = -1.0, CallFlatSlope = -1.0;
int     KwReversedCount = 0;
int     KwRegNodeCount = 0;
char*   KwBackEdge  = NULL;       // per link: closes a directed cycle
int     KwBackEdgeCount = 0;
int     KwSplitNodeCount = 0;
long    KwStamp = 0;              // incremented once per routing sweep

static char*   SplitNode  = NULL; // per node: allocation active
static int*    OutStart   = NULL; // CSR of conduit outlets per node
static int*    OutList    = NULL;
static long*   AllocStamp = NULL; // per node: sweep stamp of cached allocation
static double* AllocQ     = NULL; // per link: allocated inflow (cfs)
static char*   Done       = NULL; // per CSR slot: outlet capped in water-filling
static char*   RegNode    = NULL; // per node: allocated junction with a regulator outlet
static char*   Reversed   = NULL; // per link: adverse conduit reversed (lives from
                                  // kwmod_reverseAdverse to kwmod_close)
static char*   FlatMode   = NULL; // per link: 1 passes through, 2 regraded (flat mode)
static char*   DummyNode  = NULL; // per node: split junction with a DUMMY outlet
static char*   InCycle    = NULL; // per link: lies on a directed cycle (loops)
static char*   Affected   = NULL; // per link: reachable from a loop's guesses
int     KwFlatPassCount = 0, KwFlatGradeCount = 0, KwDummyNodeCount = 0;

// --- run statistics (exposed through swmm_getKwStats)
static double StatAllocs, StatMaxImbalance, StatLoopSteps, StatSweeps,
              StatMaxSweeps, StatNonConv, StatMaxResidual, StatHeadIters;
static double StatFlatVolume, StatHglSteps, StatHglMax, StatStrictN, StatStrictMax,
              StatGateFallback, StatInletLimited;
static int    StatHglLink = -1;
static int*    HglSteps  = NULL; // per link: steps with adverse head (HGL_CHECK)
static double* HglMaxL   = NULL; // per link: largest adverse head (ft)

static double branchCap(int L)
//  A conduit outlet's most flow: barrels x full flow, or with the ENVELOPE
//  option barrels x beta x Smax (1.0757 x full flow for a circular pipe), which
//  the kinematic-wave solver then also accepts; never above the conduit's own
//  flow limit, zero when it is closed.
{
    int k = Link[L].subIndex;
    double cap = Link[L].qFull * Conduit[k].barrels;
    if ( KwFeatures & KWF_ENVELOPE ) cap = MAX(cap, Conduit[k].qMax * Conduit[k].barrels);
    if ( Link[L].qLimit > 0.0 ) cap = MIN(cap, Link[L].qLimit);
    if ( Link[L].setting == 0.0 ) cap = 0.0;          // closed conduit
    return MAX(cap, 0.0);
}

static double inletEnergy(TXsect* xs, double q, double ke)
//  Depth of water above a conduit's inlet invert needed to pass q (per barrel)
//  under inlet control: critical depth plus (1 + entrance loss) velocity heads.
{
    double yc, a, v;
    if ( q <= 0.0 ) return 0.0;
    yc = xsect_getYcrit(xs, q);
    if ( yc > xs->yFull ) yc = xs->yFull;
    a = xsect_getAofY(xs, yc);
    if ( a <= 0.0 ) return 0.0;
    v = q / a;
    return yc + (1.0 + ke) * v * v / (2.0 * GRAVITY);
}

static int CountInlet = 0;       // count inlet-limited outlets only in a final allocation

static double inletQ(int L, double h, double cap)
//  INLET option: the most a conduit's entrance passes with water h ft above its
//  inlet invert (inletEnergy(q) = h, by bisection; it rises with q, so the
//  common level stays monotone). Returns cap when the entrance does not limit.
{
    int    k = Link[L].subIndex, it;
    double nb = Conduit[k].barrels, ke = Link[L].cLossInlet, lo = 0.0, hi, q;
    TXsect* xs = &Link[L].xsect;
    if ( h <= 0.0 || cap <= 0.0 ) return 0.0;
    hi = cap / nb;
    if ( inletEnergy(xs, hi, ke) <= h ) return cap;
    for ( it = 0; it < 60; it++ )
    {
        q = 0.5 * (lo + hi);
        if ( inletEnergy(xs, q, ke) <= h ) lo = q; else hi = q;
        if ( hi - lo <= 1.0e-12 * cap ) break;
    }
    if ( CountInlet ) StatInletLimited += 1.0;
    return lo * nb;
}

//=============================================================================
//  v1.3.1: the area on the rising limb of S(A) that carries section factor s,
//  for sFull < s < sMax, by bisection on [0, aMax] where S(A) rises.
//  xsect_getAofS returns the falling-limb area there (see kinwave.c, ENVELOPE).
double kwmod_risingAofS(TXsect* xsect, double s)
{
    double lo = 0.0, hi = xsect_getAmax(xsect), mid;
    int i;
    if ( s <= 0.0 ) return 0.0;
    if ( s >= xsect->sMax ) return hi;
    for ( i = 0; i < 60; i++ )
    {
        mid = 0.5 * (lo + hi);
        if ( xsect_getSofA(xsect, mid) < s ) lo = mid; else hi = mid;
        if ( hi - lo <= 1.0e-10 * xsect->aFull ) break;
    }
    return 0.5 * (lo + hi);
}

static double branchQ(int L, double y, double cap)
{
    int k = Link[L].subIndex;
    double h = y - Link[L].offset1, a, q;
    if ( cap <= 0.0 || h <= 0.0 ) return 0.0;
    if ( KwFeatures & KWF_ENVELOPE )
    {
        // --- monotone envelope of the section factor: above the depth where
        //     S(A) peaks, a conduit keeps its peak conveyance (beta x Smax)
        double aMax = xsect_getAmax(&Link[L].xsect);
        a = xsect_getAofY(&Link[L].xsect, MIN(h, Link[L].xsect.yFull));
        if ( a >= aMax || h >= Link[L].xsect.yFull ) q = Conduit[k].barrels * Conduit[k].qMax;
        else q = Conduit[k].barrels * Conduit[k].beta * xsect_getSofA(&Link[L].xsect, a);
    }
    else
    {
        if ( h >= Link[L].xsect.yFull ) q = cap;
        else
        {
            a = xsect_getAofY(&Link[L].xsect, h);
            q = Conduit[k].barrels * Conduit[k].beta * xsect_getSofA(&Link[L].xsect, a);
        }
    }
    q = MIN(q, cap);
    if ( KwFeatures & KWF_INLET ) q = MIN(q, inletQ(L, h, cap));
    return q;
}

static void freeRun(void)
{
    FREE(SplitNode); FREE(OutStart); FREE(OutList);
    FREE(AllocStamp); FREE(AllocQ); FREE(KwBackEdge); FREE(Done); FREE(RegNode);
    FREE(DummyNode); FREE(InCycle); FREE(Affected); FREE(HglSteps); FREE(HglMaxL);
}

int kwmod_init(void)
//  Called from toposort_sortLinks (KW/SF only) after the adjacency is known.
{
    int i, j, n;
    freeRun();
    StatAllocs = StatMaxImbalance = StatLoopSteps = StatSweeps = 0.0;
    StatMaxSweeps = StatNonConv = StatMaxResidual = StatHeadIters = 0.0;
    StatHglSteps = StatHglMax = StatStrictN = StatStrictMax = 0.0;
    StatGateFallback = StatInletLimited = 0.0;
    StatHglLink = -1;
    KwBackEdgeCount = 0;
    KwSplitNodeCount = 0;
    KwRegNodeCount = 0;
    KwDummyNodeCount = 0;
    KwStamp = 0;
    n = Nobjects[NODE];
    SplitNode  = (char*)  calloc(n + 1, sizeof(char));
    OutStart   = (int*)   calloc(n + 1, sizeof(int));
    AllocStamp = (long*)  calloc(n + 1, sizeof(long));
    OutList    = (int*)   calloc(Nobjects[LINK] + 1, sizeof(int));
    AllocQ     = (double*)calloc(Nobjects[LINK] + 1, sizeof(double));
    KwBackEdge = (char*)  calloc(Nobjects[LINK] + 1, sizeof(char));
    Done       = (char*)  calloc(Nobjects[LINK] + 1, sizeof(char));
    RegNode    = (char*)  calloc(n + 1, sizeof(char));
    DummyNode  = (char*)  calloc(n + 1, sizeof(char));
    if ( !SplitNode || !OutStart || !AllocStamp || !OutList || !AllocQ || !KwBackEdge || !Done ||
         !RegNode || !DummyNode )
        return 0;
    for ( j = 0; j < Nobjects[LINK]; j++ ) OutStart[Link[j].node1 + 1]++;
    for ( i = 0; i < n; i++ ) OutStart[i + 1] += OutStart[i];
    {
        int* fill = (int*)calloc(n + 1, sizeof(int));
        if ( !fill ) return 0;
        for ( j = 0; j < Nobjects[LINK]; j++ )
        {
            i = Link[j].node1;
            OutList[OutStart[i] + fill[i]] = j;
            fill[i]++;
        }
        free(fill);
    }
    for ( i = 0; i < n; i++ ) AllocStamp[i] = -1;
    return 1;
}

void kwmod_close(void)
{
    freeRun();
    FREE(Reversed);
    FREE(FlatMode);
}

void kwmod_reverseAdverse(void)
//  Called from routing_open (KW/SF only) before the links are sorted. With
//  KwReverseMode on, every non-dummy conduit with an adverse slope is reversed
//  exactly as conduit_validate() reverses it for dynamic wave: end nodes,
//  offsets and loss coefficients swap, the slope turns positive, and
//  Link.direction = -1 so reported flows keep the direction the conduit was
//  drawn in (negative when water runs from its drawn downstream end).
{
    int j;
    FREE(Reversed);
    KwReversedCount = 0;
    if ( !KwReverseMode ) return;
    Reversed = (char*)calloc(Nobjects[LINK] + 1, sizeof(char));
    if ( !Reversed ) { report_writeErrorMsg(ERR_MEMORY, ""); return; }
    for ( j = 0; j < Nobjects[LINK]; j++ )
    {
        if ( Link[j].type != CONDUIT || Link[j].xsect.type == DUMMY ) continue;
        if ( Conduit[Link[j].subIndex].slope >= 0.0 ) continue;
        if ( FlatMode && FlatMode[j] ) continue;          // flat mode took it
        link_reverseConduit(j);
        Reversed[j] = 1;
        KwReversedCount++;
    }
}

int kwmod_isReversed(int link)
{
    return Reversed ? Reversed[link] : 0;
}

static int isRegulator(int L)
{
    return Link[L].type == ORIFICE || Link[L].type == WEIR || Link[L].type == OUTLET;
}

int kwmod_hasRegulatorOutlet(int node)
//  TRUE if a weir, orifice or outlet link leaves this node.
{
    int m;
    if ( !OutStart ) return 0;
    for ( m = OutStart[node]; m < OutStart[node + 1]; m++ )
        if ( isRegulator(OutList[m]) ) return 1;
    return 0;
}

static int hasDummyOutlet(int node)
{
    int m, L;
    for ( m = OutStart[node]; m < OutStart[node + 1]; m++ )
    {
        L = OutList[m];
        if ( Link[L].type == CONDUIT && Link[L].xsect.type == DUMMY ) return 1;
    }
    return 0;
}

int kwmod_canSplit(int node)
//  A junction can be allocated if split mode is on and every outlet is a real
//  conduit, a weir, an orifice or an outlet (no pump; a DUMMY conduit only with
//  the DUMMY option).
{
    int m, L;
    if ( KwSplitMode == 0 || !SplitNode ) return 0;
    if ( Node[node].type == STORAGE || Node[node].type == DIVIDER ||
         Node[node].type == OUTFALL ) return 0;
    for ( m = OutStart[node]; m < OutStart[node + 1]; m++ )
    {
        L = OutList[m];
        if ( isRegulator(L) ) continue;
        if ( Link[L].type != CONDUIT ) return 0;
        if ( Link[L].xsect.type == DUMMY && !(KwFeatures & KWF_DUMMY) ) return 0;
    }
    return 1;
}

void kwmod_markSplitNode(int node)
{
    if ( SplitNode && !SplitNode[node] )
    {
        SplitNode[node] = 1; KwSplitNodeCount++;
        if ( kwmod_hasRegulatorOutlet(node) ) { RegNode[node] = 1; KwRegNodeCount++; }
        if ( (KwFeatures & KWF_DUMMY) && hasDummyOutlet(node) ) { DummyNode[node] = 1; KwDummyNodeCount++; }
    }
}

int kwmod_isDummyNode(int node)
{
    return DummyNode ? DummyNode[node] : 0;
}

int kwmod_isSplitNode(int node)
{
    return SplitNode ? SplitNode[node] : 0;
}

int kwmod_isRegNode(int node)
{
    return RegNode ? RegNode[node] : 0;
}

static double outletQ(int L, double y)
//  (a DUMMY outlet is handled by allocateLevel itself and contributes 0 here)
//  Flow outlet L takes when the junction's water stands y ft above its invert.
//  A conduit: normal flow at depth y - offset, capped at its capacity (as in
//  HEAD). A weir, orifice or outlet: SWMM5's own equation for it (weir_getInflow,
//  orifice_getInflow, outlet_getInflow through link_getInflow), which under
//  KW/SF takes the downstream head as the upstream invert (free discharge),
//  exactly as it does for a regulator leaving a storage unit. The node's depth
//  is set to y only for the call and then restored.
{
    int    n1;
    double save, q;
    if ( Link[L].type == CONDUIT && Link[L].xsect.type == DUMMY ) return 0.0;
    if ( Link[L].type == CONDUIT ) return branchQ(L, y, branchCap(L));
    n1 = Link[L].node1;
    save = Node[n1].newDepth;
    Node[n1].newDepth = y;
    q = link_getInflow(L);
    Node[n1].newDepth = save;
    return MAX(q, 0.0);
}

static void allocateLevel(int node)
//  Junctions with a weir, orifice or outlet among their outlets, in every
//  split mode: find the one water level y at which the outlets together carry
//  the node's outflow, sum_k Q_k(y) = Q, by bisection on y. The level cannot
//  rise above the node's full depth plus its surcharge depth; at that level
//  each outlet takes what it can and the rest stays at the node (flooding), as
//  for a conduit junction whose outlets are all full.
{
    int    m, L, iter;
    double qT = Node[node].inflow + Node[node].overflow;
    double yLim, y0, y1, y, sum, qMax, q;
    double sumFree = 0.0, sumCapped = 0.0;

    for ( m = OutStart[node]; m < OutStart[node + 1]; m++ ) AllocQ[OutList[m]] = 0.0;
    StatAllocs += 1.0;
    if ( qT <= 0.0 ) return;

    yLim = Node[node].fullDepth + Node[node].surDepth;
    for ( m = OutStart[node]; m < OutStart[node + 1]; m++ )
    {
        L = OutList[m];
        if ( Link[L].type == CONDUIT && Link[L].xsect.type != DUMMY )
            yLim = MAX(yLim, Link[L].offset1 + Link[L].xsect.yFull);
    }

    // --- DUMMY option: a DUMMY outlet carries whatever reaches its invert, so
    //     the level cannot rise above the lowest DUMMY invert; the other outlets
    //     take their flows at that level and the DUMMY outlets there share the
    //     rest equally (below it they take nothing)
    if ( DummyNode && DummyNode[node] )
    {
        double yD = -1.0, qOth = 0.0; int nD = 0;
        for ( m = OutStart[node]; m < OutStart[node + 1]; m++ )
        {
            L = OutList[m];
            if ( Link[L].type == CONDUIT && Link[L].xsect.type == DUMMY )
                yD = (yD < 0.0) ? Link[L].offset1 : MIN(yD, Link[L].offset1);
        }
        for ( m = OutStart[node]; m < OutStart[node + 1]; m++ ) qOth += outletQ(OutList[m], yD);
        if ( qT > qOth )
        {
            for ( m = OutStart[node]; m < OutStart[node + 1]; m++ )
            {
                L = OutList[m];
                if ( Link[L].type == CONDUIT && Link[L].xsect.type == DUMMY )
                { if ( Link[L].offset1 == yD ) nD++; }
                else AllocQ[L] = outletQ(L, yD);
            }
            for ( m = OutStart[node]; m < OutStart[node + 1]; m++ )
            {
                L = OutList[m];
                if ( Link[L].type == CONDUIT && Link[L].xsect.type == DUMMY && Link[L].offset1 == yD )
                    AllocQ[L] = (qT - qOth) / nD;
            }
            return;
        }
        yLim = yD;
    }
    qMax = 0.0;
    for ( m = OutStart[node]; m < OutStart[node + 1]; m++ ) qMax += outletQ(OutList[m], yLim);
    if ( qMax <= 0.0 ) return;

    // --- more arrives than the outlets can pass at the highest level
    if ( qT >= qMax )
    {
        CountInlet = 1;
        for ( m = OutStart[node]; m < OutStart[node + 1]; m++ )
        {
            L = OutList[m];
            AllocQ[L] = outletQ(L, yLim);
        }
        CountInlet = 0;
        return;
    }

    // --- bisection on the level: sum(y0) < qT <= sum(y1) throughout
    y0 = 0.0; y1 = yLim;
    for ( iter = 0; iter < 100; iter++ )
    {
        y = 0.5 * (y0 + y1);
        sum = 0.0;
        for ( m = OutStart[node]; m < OutStart[node + 1]; m++ ) sum += outletQ(OutList[m], y);
        if ( sum >= qT ) y1 = y; else y0 = y;
        if ( y1 - y0 <= 1.0e-10 * MAX(yLim, 1.0) ) break;
    }
    StatHeadIters += (double)(iter + 1);

    // --- take the outlets' flows at y1 (together at least qT) and close the
    //     small surplus on those below a cap; a conduit at its cap keeps
    //     exactly its cap, as in HEAD, so the KW solver still sees it full
    CountInlet = 1;
    for ( m = OutStart[node]; m < OutStart[node + 1]; m++ )
    {
        L = OutList[m];
        q = outletQ(L, y1);
        AllocQ[L] = q;
        if ( Link[L].type == CONDUIT && q >= branchCap(L) ) sumCapped += q;
        else sumFree += q;
    }
    CountInlet = 0;
    if ( sumFree > 0.0 && qT > sumCapped )
    {
        for ( m = OutStart[node]; m < OutStart[node + 1]; m++ )
        {
            L = OutList[m];
            if ( Link[L].type == CONDUIT && AllocQ[L] >= branchCap(L) ) continue;
            AllocQ[L] *= (qT - sumCapped) / sumFree;
        }
    }
    else if ( sumFree + sumCapped > 0.0 )
    {
        for ( m = OutStart[node]; m < OutStart[node + 1]; m++ )
            AllocQ[OutList[m]] *= qT / (sumFree + sumCapped);
    }

    // --- conservation check (always on)
    sum = 0.0;
    for ( m = OutStart[node]; m < OutStart[node + 1]; m++ ) sum += AllocQ[OutList[m]];
    q = fabs(sum - qT);
    if ( q > StatMaxImbalance ) StatMaxImbalance = q;
}

static void allocate(int node)
{
    int m, L, iter, nOut = OutStart[node + 1] - OutStart[node];
    double qT = Node[node].inflow + Node[node].overflow;
    double capSum = 0.0, sum, y0, y1, y, f;
    double w, wSum, remaining;

    for ( m = OutStart[node]; m < OutStart[node + 1]; m++ )
    {
        L = OutList[m];
        AllocQ[L] = 0.0;
        capSum += branchCap(L);
    }
    StatAllocs += 1.0;
    if ( qT <= 0.0 || capSum <= 0.0 || nOut == 0 ) return;

    // --- everything full: each branch takes its cap, excess stays at node
    if ( qT >= capSum )
    {
        for ( m = OutStart[node]; m < OutStart[node + 1]; m++ )
        {
            L = OutList[m];
            AllocQ[L] = branchCap(L);
        }
        return;
    }

    // --- AREA_GATE option: last step's flow areas say which outlets were
    //     running; if the common level now says otherwise for any of them (an
    //     overflow outlet starting or stopping), allocate this step by HEAD
    int useHead = (KwSplitMode == 1);
    if ( KwSplitMode == 3 && (KwFeatures & KWF_AREAGATE) )
    {
        double yH0 = 0.0, yH1 = 0.0, s;
        for ( m = OutStart[node]; m < OutStart[node + 1]; m++ )
        {   L = OutList[m]; yH1 = MAX(yH1, Link[L].offset1 + Link[L].xsect.yFull); }
        for ( iter = 0; iter < 80; iter++ )
        {
            y = 0.5 * (yH0 + yH1); s = 0.0;
            for ( m = OutStart[node]; m < OutStart[node + 1]; m++ )
            {   L = OutList[m]; s += branchQ(L, y, branchCap(L)); }
            if ( fabs(s - qT) <= 1.0e-10 * capSum ) break;
            if ( s > qT ) yH1 = y; else yH0 = y;
        }
        for ( m = OutStart[node]; m < OutStart[node + 1]; m++ )
        {
            L = OutList[m];
            if ( branchCap(L) <= 0.0 ) continue;
            if ( (y > Link[L].offset1) != (Conduit[Link[L].subIndex].a1 > 0.0) ) { useHead = 1; break; }
        }
        if ( useHead ) StatGateFallback += 1.0;
    }

    if ( useHead )
    {
        // --- common allocation head by bisection on a monotone function
        y0 = 0.0; y1 = 0.0;
        for ( m = OutStart[node]; m < OutStart[node + 1]; m++ )
        {
            L = OutList[m];
            y1 = MAX(y1, Link[L].offset1 + Link[L].xsect.yFull);
        }
        y = 0.5 * (y0 + y1);
        for ( iter = 0; iter < 80; iter++ )
        {
            y = 0.5 * (y0 + y1);
            sum = 0.0;
            for ( m = OutStart[node]; m < OutStart[node + 1]; m++ )
            {
                L = OutList[m];
                sum += branchQ(L, y, branchCap(L));
            }
            f = sum - qT;
            if ( fabs(f) <= 1.0e-10 * capSum ) break;
            if ( f > 0.0 ) y1 = y; else y0 = y;
        }
        StatHeadIters += (double)(iter + 1);
        // --- close the tiny bisection residual exactly on the branches that
        //     are below their cap; a capped branch keeps exactly its cap, so
        //     the KW solver still sees it as running full (a scaled 0.9999999
        //     of qFull would flip its inlet area to the lower root of S(A))
        {
            double sumFree = 0.0, sumCapped = 0.0, cap;
            CountInlet = 1;
            for ( m = OutStart[node]; m < OutStart[node + 1]; m++ )
            {
                L = OutList[m];
                cap = branchCap(L);
                AllocQ[L] = branchQ(L, y, cap);
                if ( AllocQ[L] >= cap ) sumCapped += AllocQ[L];
                else sumFree += AllocQ[L];
            }
            CountInlet = 0;
            if ( sumFree > 0.0 && qT > sumCapped )
            {
                for ( m = OutStart[node]; m < OutStart[node + 1]; m++ )
                {
                    L = OutList[m];
                    if ( AllocQ[L] < branchCap(L) )
                        AllocQ[L] = MIN(AllocQ[L] * (qT - sumCapped) / sumFree, branchCap(L));
                }
            }
            else if ( sumCapped > qT )
            {
                // --- the bisection stopped just past an outlet's cap while Q is
                //     just below it (its tolerance is relative to the junction's
                //     total capacity): the capped outlets alone exceed Q, so scale
                //     every outlet down to Q; reducing never breaks a cap
                for ( m = OutStart[node]; m < OutStart[node + 1]; m++ )
                    AllocQ[OutList[m]] *= qT / (sumFree + sumCapped);
            }
            else if ( sumFree + sumCapped <= 0.0 )
                for ( m = OutStart[node]; m < OutStart[node + 1]; m++ )
                {   L = OutList[m]; AllocQ[L] = qT * branchCap(L) / capSum; }
        }
    }
    else
    {
        // --- proportional (CAPACITY or AREA) with water-filling at the caps;
        //     one capped flag per outlet, however many outlets the junction has
        char* done = Done + OutStart[node];
        int  useArea = (KwSplitMode == 3);
        remaining = qT;
        memset(done, 0, nOut);
        if ( useArea )
        {
            wSum = 0.0;
            for ( m = OutStart[node]; m < OutStart[node + 1]; m++ )
            {
                L = OutList[m];
                if ( branchCap(L) > 0.0 )
                    wSum += Conduit[Link[L].subIndex].a1 * Conduit[Link[L].subIndex].barrels;
            }
            if ( wSum <= 0.0 ) useArea = 0;   // cold start: fall back to capacity
        }
        for ( iter = 0; iter < 2 * nOut + 2 && remaining > 0.0; iter++ )
        {
            int capped = 0;
            wSum = 0.0;
            for ( m = OutStart[node]; m < OutStart[node + 1]; m++ )
            {
                int idx = m - OutStart[node];
                L = OutList[m];
                if ( done[idx] ) continue;
                w = useArea ? Conduit[Link[L].subIndex].a1 * Conduit[Link[L].subIndex].barrels
                            : branchCap(L);
                if ( branchCap(L) <= 0.0 ) w = 0.0;
                wSum += w;
            }
            if ( wSum <= 0.0 )
            {
                // --- every outlet still open has zero weight (AREA: no upstream flow area last step)
                //     while water is left: weigh the rest by capacity instead of leaving it at the node
                if ( useArea ) { useArea = 0; continue; }
                break;
            }
            for ( m = OutStart[node]; m < OutStart[node + 1]; m++ )
            {
                int idx = m - OutStart[node];
                double cap;
                L = OutList[m];
                if ( done[idx] ) continue;
                w = useArea ? Conduit[Link[L].subIndex].a1 * Conduit[Link[L].subIndex].barrels
                            : branchCap(L);
                cap = branchCap(L);
                if ( cap <= 0.0 ) w = 0.0;
                AllocQ[L] = remaining * w / wSum;
                if ( AllocQ[L] > cap ) { AllocQ[L] = cap; done[idx] = 1; capped = 1; }
            }
            if ( !capped ) break;
            // --- recompute what is left for the uncapped branches
            remaining = qT;
            for ( m = OutStart[node]; m < OutStart[node + 1]; m++ )
            {
                int idx = m - OutStart[node];
                if ( done[idx] ) remaining -= AllocQ[OutList[m]];
            }
        }
    }

    // --- conservation check (always on): allocations never create water
    sum = 0.0;
    for ( m = OutStart[node]; m < OutStart[node + 1]; m++ ) sum += AllocQ[OutList[m]];
    f = fabs(sum - MIN(qT, capSum));
    if ( f > StatMaxImbalance ) StatMaxImbalance = f;
}

double kwmod_getOutflow(int node, int link)
//  Replaces Node[].inflow + Node[].overflow for split junctions: returns the
//  share of the node's outflow allocated to this outlet link. All shares are
//  computed together at the first outlet touched in a sweep, so the result
//  does not depend on which outlet is evaluated first.
{
    if ( AllocStamp[node] != KwStamp )
    {
        if ( RegNode[node] || DummyNode[node] ) allocateLevel(node);
        else allocate(node);
        AllocStamp[node] = KwStamp;
    }
    return AllocQ[link];
}

void kwmod_noteLoopStep(int sweeps, double residual, int converged)
{
    StatLoopSteps += 1.0;
    StatSweeps += sweeps;
    if ( sweeps > StatMaxSweeps ) StatMaxSweeps = sweeps;
    if ( !converged ) StatNonConv += 1.0;
    if ( residual > StatMaxResidual ) StatMaxResidual = residual;
}

void kwmod_getStats(double* v)
//  v[0] split nodes, v[1] back-edge links, v[2] allocations made,
//  v[3] max allocation imbalance (cfs), v[4] steps iterated for loops,
//  v[5] mean sweeps per iterated step, v[6] max sweeps, v[7] steps that hit
//  the sweep cap, v[8] max final loop residual (cfs), v[9] mean head iterations
{
    v[0] = KwSplitNodeCount;
    v[1] = KwBackEdgeCount;
    v[2] = StatAllocs;
    v[3] = StatMaxImbalance;
    v[4] = StatLoopSteps;
    v[5] = StatLoopSteps > 0 ? StatSweeps / StatLoopSteps : 0.0;
    v[6] = StatMaxSweeps;
    v[7] = StatNonConv;
    v[8] = StatMaxResidual;
    v[9] = StatAllocs > 0 ? StatHeadIters / StatAllocs : 0.0;
}

void kwmod_getStatsEx(double* v, int n)
//  v[0..9] as kwmod_getStats, then (v1.3): v[10] adverse conduits passed through
//  (flat mode), v[11] adverse conduits regraded, v[12] volume through the
//  passed-through conduits (ft3), v[13] steps with adverse head around a loop,
//  v[14] largest such head difference (ft), v[15] conduit steps STRICT_KW
//  changed, v[16] the most water one of those steps would have made or lost
//  in stock 5.2.4 (ft3), v[17] junctions with a DUMMY outlet split, v[18] AREA steps
//  that fell back to HEAD, v[19] outlet allocations limited by inlet control
{
    double w[20];
    int i;
    kwmod_getStats(w);
    w[10] = KwFlatPassCount;  w[11] = KwFlatGradeCount; w[12] = StatFlatVolume;
    w[13] = StatHglSteps;     w[14] = StatHglMax;       w[15] = StatStrictN;
    w[16] = StatStrictMax;    w[17] = KwDummyNodeCount; w[18] = StatGateFallback;
    w[19] = StatInletLimited;
    for ( i = 0; i < n && i < 20; i++ ) v[i] = w[i];
}

int kwmod_hglLink(void) { return StatHglLink; }

int kwmod_hglList(int* links, int* steps, double* heads, int nMax)
//  HGL_CHECK: up to nMax conduits with adverse head, most steps first (ties by
//  ID), for the report. Returns how many conduits had any.
{
    int j, n = 0, i, total = 0;
    if ( !HglSteps ) return 0;
    for ( j = 0; j < Nobjects[LINK]; j++ )
    {
        if ( HglSteps[j] <= 0 ) continue;
        total++;
        // --- insertion into the top nMax
        for ( i = n; i > 0; i-- )
        {
            int k = links[i - 1];
            if ( HglSteps[k] > HglSteps[j] ||
                 (HglSteps[k] == HglSteps[j] && strcmp(Link[k].ID, Link[j].ID) < 0) ) break;
            if ( i < nMax ) { links[i] = links[i - 1]; steps[i] = steps[i - 1]; heads[i] = heads[i - 1]; }
        }
        if ( i < nMax ) { links[i] = j; steps[i] = HglSteps[j]; heads[i] = HglMaxL[j]; if ( n < nMax ) n++; }
    }
    return total;
}

//=============================================================================
//  Settings: the caller's, else a ;;KW_OPTIONS line in [OPTIONS], else off
//=============================================================================
void kwmod_callOptions(int split, int loop)
{
    CallSplit = (split >= 0 && split <= 3) ? split : 0; KwSplitMode = CallSplit;
    CallLoop = loop ? 1 : 0;                              KwLoopMode = CallLoop;
}
void kwmod_callReverse(int reverse) { CallReverse = reverse ? 1 : 0; KwReverseMode = CallReverse; }
void kwmod_callFeatures(int f)      { CallFeatures = f & KWF_ALL; KwFeatures = CallFeatures; }
void kwmod_callFlat(double length, double slope)
{
    if ( length > 0.0 ) { CallFlatLength = length; KwFlatLength = length; }
    if ( slope > 0.0 )  { CallFlatSlope = slope;   KwFlatSlope = slope; }
}

void kwmod_beginInput(void)
//  Called before a project's input is read: start from the caller's settings,
//  or from off, so a ;;KW_OPTIONS line in one file never leaks into the next.
{
    KwSplitMode   = CallSplit >= 0 ? CallSplit : 0;
    KwLoopMode    = CallLoop >= 0 ? CallLoop : 0;
    KwReverseMode = CallReverse >= 0 ? CallReverse : 0;
    KwFeatures    = CallFeatures >= 0 ? CallFeatures : 0;
    KwFlatLength  = CallFlatLength > 0.0 ? CallFlatLength : 10.0;
    KwFlatSlope   = CallFlatSlope > 0.0 ? CallFlatSlope : 0.001;
    KwFromPragma  = 0;
    KwPragmaBad[0] = 0;
    tranrout_beginInput();                 // swmm5-transport
}

void kwmod_transportDefaults(void)
//  swmm5-transport: under FLOW_ROUTING TRANSPORT, junctions with several
//  outlets are split by HEAD and directed loops are iterated, unless the
//  caller or a ;;KW_OPTIONS line chose otherwise. Adverse conduits stay
//  refused (ERROR 115) unless reversal is asked for.
{
    if ( CallSplit < 0 && !(KwFromPragma & 1) ) KwSplitMode = 1;
    if ( CallLoop < 0 && !(KwFromPragma & 2) )  KwLoopMode = 1;
}

static const char* FeatureWords[] = { "INLET", "ENVELOPE", "AREA_GATE", "DUMMY", "FLAT",
    "LOOP_SCOPE", "WEIGHTED_CUTS", "AITKEN", "STRICT_KW", "KW_STORAGE", "HGL_CHECK", NULL };

const char* kwmod_featureWord(int bit)
{
    int i;
    for ( i = 0; FeatureWords[i]; i++ ) if ( (1 << i) == bit ) return FeatureWords[i];
    return "";
}

static void pragmaBad(const char* w)
{
    if ( !KwPragmaBad[0] ) { strncpy(KwPragmaBad, w, sizeof(KwPragmaBad) - 1); KwPragmaBad[sizeof(KwPragmaBad) - 1] = 0; }
}

void kwmod_pragma(const char* line)
//  A comment line in [OPTIONS] of the form
//      ;;KW_OPTIONS SPLIT=HEAD LOOP=ON REVERSE=OFF FEATURES=INLET,ENVELOPE FLAT_LENGTH=10 FLAT_SLOPE=0.001
//  Stock EPA SWMM reads it as a comment. Here each setting applies unless the
//  caller already set it. SPLIT: NONE|STOCK|OFF|HEAD|CAPACITY|AREA or 0-3;
//  LOOP and REVERSE: ON|OFF|YES|NO|1|0; FEATURES: names or a number.
{
    char buf[1024], *p, *w, *v;
    strncpy(buf, line, sizeof(buf) - 1); buf[sizeof(buf) - 1] = 0;
    p = buf;
    while ( *p == ' ' || *p == '\t' ) p++;
    if ( *p != ';' ) return;
    while ( *p == ';' || *p == ' ' || *p == '\t' ) p++;
    if ( strncmp(p, "KW_OPTIONS", 10) != 0 && strncmp(p, "kw_options", 10) != 0 ) return;
    p += 10;
    for ( w = strtok(p, " \t\r\n"); w; w = strtok(NULL, " \t\r\n") )
    {
        char key[64], *s;
        v = strchr(w, '=');
        if ( !v ) { pragmaBad(w); continue; }
        *v++ = 0;
        strncpy(key, w, sizeof(key) - 1); key[sizeof(key) - 1] = 0;
        for ( s = key; *s; s++ ) *s = (char)toupper((unsigned char)*s);
        for ( s = v; *s; s++ ) *s = (char)toupper((unsigned char)*s);
        if ( strcmp(key, "SPLIT") == 0 )
        {
            int m = -1;
            if ( !strcmp(v, "NONE") || !strcmp(v, "STOCK") || !strcmp(v, "OFF") || !strcmp(v, "0") ) m = 0;
            else if ( !strcmp(v, "HEAD") || !strcmp(v, "1") ) m = 1;
            else if ( !strcmp(v, "CAPACITY") || !strcmp(v, "2") ) m = 2;
            else if ( !strcmp(v, "AREA") || !strcmp(v, "3") ) m = 3;
            if ( m < 0 ) { pragmaBad(v); continue; }
            if ( CallSplit < 0 ) { KwSplitMode = m; KwFromPragma |= 1; }
        }
        else if ( strcmp(key, "LOOP") == 0 || strcmp(key, "REVERSE") == 0 )
        {
            int on = -1;
            if ( !strcmp(v, "ON") || !strcmp(v, "YES") || !strcmp(v, "1") || !strcmp(v, "ITERATE") ) on = 1;
            else if ( !strcmp(v, "OFF") || !strcmp(v, "NO") || !strcmp(v, "0") || !strcmp(v, "STOCK") ) on = 0;
            if ( on < 0 ) { pragmaBad(v); continue; }
            if ( key[0] == 'L' ) { if ( CallLoop < 0 ) { KwLoopMode = on; KwFromPragma |= 2; } }
            else                 { if ( CallReverse < 0 ) { KwReverseMode = on; KwFromPragma |= 4; } }
        }
        else if ( strcmp(key, "FEATURES") == 0 )
        {
            int f = 0, i, ok;
            char *t = v, *c;
            if ( v[0] >= '0' && v[0] <= '9' ) f = atoi(v) & KWF_ALL;
            else while ( t && *t )
            {
                c = strchr(t, ',');
                if ( c ) *c = 0;
                ok = 0;
                for ( i = 0; FeatureWords[i]; i++ ) if ( !strcmp(t, FeatureWords[i]) ) { f |= (1 << i); ok = 1; }
                if ( !strcmp(t, "NONE") ) ok = 1;
                if ( !ok && *t ) pragmaBad(t);
                t = c ? c + 1 : NULL;
            }
            if ( CallFeatures < 0 ) { KwFeatures = f; KwFromPragma |= 8; }
        }
        else if ( strcmp(key, "ROUTING") == 0 )                  // swmm5-transport
        {
            if ( !strcmp(v, "TRANSPORT") ) tranrout_pragma(1);
            else if ( !strcmp(v, "KINWAVE") || !strcmp(v, "STOCK") ) tranrout_pragma(0);
            else pragmaBad(v);
        }
        else if ( strcmp(key, "FLAT_LENGTH") == 0 || strcmp(key, "FLAT_SLOPE") == 0 )
        {
            double x = atof(v);
            if ( x <= 0.0 ) { pragmaBad(v); continue; }
            if ( key[5] == 'L' ) { if ( CallFlatLength <= 0.0 ) { KwFlatLength = x; KwFromPragma |= 16; } }
            else                 { if ( CallFlatSlope <= 0.0 ) { KwFlatSlope = x; KwFromPragma |= 16; } }
        }
        else pragmaBad(key);
    }
}

//=============================================================================
//  FLAT option: screening treatment of adverse conduits
//=============================================================================
void kwmod_flatAdverse(void)
//  Called from routing_open (KW/SF) before kwmod_reverseAdverse. With FLAT on,
//  an adverse conduit no longer than KwFlatLength passes its inflow straight
//  through (as a DUMMY link would) in the direction it was drawn; any other
//  adverse conduit that ends at an outfall, or every other one when reversal
//  is off, is given the grade KwFlatSlope in its drawn direction (its beta,
//  full flow and maximum flow are rescaled with the square root of the slope).
//  What is left is reversed if reversal is on, else stays ERROR 115.
{
    int j, k;
    double lenFt;
    FREE(FlatMode);
    KwFlatPassCount = KwFlatGradeCount = 0;
    StatFlatVolume = 0.0;
    if ( !(KwFeatures & KWF_FLAT) ) return;
    FlatMode = (char*)calloc(Nobjects[LINK] + 1, sizeof(char));
    if ( !FlatMode ) { report_writeErrorMsg(ERR_MEMORY, ""); return; }
    lenFt = KwFlatLength / UCF(LENGTH);
    for ( j = 0; j < Nobjects[LINK]; j++ )
    {
        if ( Link[j].type != CONDUIT || Link[j].xsect.type == DUMMY ) continue;
        k = Link[j].subIndex;
        if ( Conduit[k].slope >= 0.0 ) continue;
        if ( link_getLength(j) <= lenFt ) { FlatMode[j] = 1; KwFlatPassCount++; }
        else if ( Node[Link[j].node2].type == OUTFALL || !KwReverseMode )
        {
            double f = sqrt(KwFlatSlope / fabs(Conduit[k].slope));
            Conduit[k].slope = KwFlatSlope;
            Conduit[k].beta *= f;
            Link[j].qFull *= f;
            Conduit[k].qMax *= f;
            FlatMode[j] = 2; KwFlatGradeCount++;
        }
    }
}

int kwmod_flatMode(int link) { return FlatMode ? FlatMode[link] : 0; }

void kwmod_noteFlatFlow(int link, double q, double dt)
{
    if ( FlatMode && FlatMode[link] == 1 ) StatFlatVolume += fabs(q) * dt;
}

void kwmod_noteStrict(double dv)
//  STRICT_KW changed a conduit step; dv = the water (ft3) the stock step would
//  have made or lost
{
    if ( dv <= 0.0 ) return;
    StatStrictN += 1.0;
    if ( dv > StatStrictMax ) StatStrictMax = dv;
}

//=============================================================================
//  Loops: which links lie on a cycle, which the loop guesses can reach
//=============================================================================
void kwmod_loopPrep(void)
//  InCycle[j]: link j lies on a directed cycle (its end nodes are in one
//  strongly connected component; Tarjan's algorithm, iterative).
//  Affected[j]: link j's upstream node can be reached from the downstream node
//  of a loop-closing link, so its flow can change from one sweep to the next.
{
    int nN = Nobjects[NODE], nL = Nobjects[LINK], i, j, top, sp, idx = 0, nc = 0;
    int *index, *low, *comp, *stack, *cs, *ci, *queue;
    char *onStack, *seen;
    if ( InCycle && Affected ) return;
    FREE(InCycle); FREE(Affected);
    InCycle = (char*)calloc(nL + 1, sizeof(char));
    Affected = (char*)calloc(nL + 1, sizeof(char));
    index = (int*)malloc((nN + 1) * sizeof(int)); low = (int*)malloc((nN + 1) * sizeof(int));
    comp = (int*)malloc((nN + 1) * sizeof(int));  stack = (int*)malloc((nN + 1) * sizeof(int));
    cs = (int*)malloc((nN + 1) * sizeof(int));    ci = (int*)malloc((nN + 1) * sizeof(int));
    queue = (int*)malloc((nN + 1) * sizeof(int));
    onStack = (char*)calloc(nN + 1, sizeof(char)); seen = (char*)calloc(nN + 1, sizeof(char));
    if ( !InCycle || !Affected || !index || !low || !comp || !stack || !cs || !ci || !queue || !onStack || !seen )
    {
        report_writeErrorMsg(ERR_MEMORY, "");
        goto done;
    }
    for ( i = 0; i < nN; i++ ) { index[i] = -1; comp[i] = -1; }
    top = 0;
    for ( i = 0; i < nN; i++ )
    {
        if ( index[i] >= 0 ) continue;
        sp = 0; cs[sp] = i; ci[sp] = OutStart[i];
        index[i] = low[i] = idx++; stack[top++] = i; onStack[i] = 1;
        while ( sp >= 0 )
        {
            int v = cs[sp];
            if ( ci[sp] < OutStart[v + 1] )
            {
                int w = Link[OutList[ci[sp]++]].node2;
                if ( index[w] < 0 )
                {
                    index[w] = low[w] = idx++; stack[top++] = w; onStack[w] = 1;
                    sp++; cs[sp] = w; ci[sp] = OutStart[w];
                }
                else if ( onStack[w] && index[w] < low[v] ) low[v] = index[w];
            }
            else
            {
                if ( low[v] == index[v] )
                {
                    int w;
                    do { w = stack[--top]; onStack[w] = 0; comp[w] = nc; } while ( w != v );
                    nc++;
                }
                sp--;
                if ( sp >= 0 && low[v] < low[cs[sp]] ) low[cs[sp]] = low[v];
            }
        }
    }
    for ( j = 0; j < nL; j++ ) InCycle[j] = (comp[Link[j].node1] == comp[Link[j].node2]);
    // --- breadth-first from the downstream node of every loop-closing link
    {
        int qh = 0, qt = 0;
        for ( j = 0; j < nL; j++ )
            if ( KwBackEdge && KwBackEdge[j] && !seen[Link[j].node2] ) { seen[Link[j].node2] = 1; queue[qt++] = Link[j].node2; }
        while ( qh < qt )
        {
            int v = queue[qh++], m;
            for ( m = OutStart[v]; m < OutStart[v + 1]; m++ )
            {
                int w = Link[OutList[m]].node2;
                if ( !seen[w] ) { seen[w] = 1; queue[qt++] = w; }
            }
        }
        for ( j = 0; j < nL; j++ ) Affected[j] = seen[Link[j].node1];
    }
done:
    FREE(index); FREE(low); FREE(comp); FREE(stack); FREE(cs); FREE(ci); FREE(queue);
    FREE(onStack); FREE(seen);
}

int kwmod_isAffected(int link) { return Affected ? Affected[link] : 1; }

void kwmod_hglCheck(void)
//  HGL_CHECK option, after each looped step: a conduit on a cycle that carries
//  at least 1% of its full flow downstream while the water level at its
//  downstream node stands above the level at its upstream node would run the
//  other way under dynamic wave. The levels are SWMM's kinematic-wave node
//  depths: the highest water surface, offsets included, among the conduits
//  that touch the node. Counts steps per conduit and in all, and keeps the
//  largest head difference.
{
    int j, any = 0;
    double d, qMin;
    if ( !InCycle ) return;
    if ( !HglSteps )
    {
        HglSteps = (int*)calloc(Nobjects[LINK] + 1, sizeof(int));
        HglMaxL  = (double*)calloc(Nobjects[LINK] + 1, sizeof(double));
        if ( !HglSteps || !HglMaxL ) { FREE(HglSteps); FREE(HglMaxL); return; }
    }
    for ( j = 0; j < Nobjects[LINK]; j++ )
    {
        if ( !InCycle[j] || Link[j].type != CONDUIT ) continue;
        qMin = MAX(FLOW_TOL, 0.01 * Link[j].qFull * Conduit[Link[j].subIndex].barrels);
        if ( Link[j].newFlow <= qMin ) continue;          // routed direction
        d = (Node[Link[j].node2].invertElev + Node[Link[j].node2].newDepth) -
            (Node[Link[j].node1].invertElev + Node[Link[j].node1].newDepth);
        if ( d > 0.001 )
        {
            any = 1;
            HglSteps[j]++;
            if ( d > HglMaxL[j] ) HglMaxL[j] = d;
            if ( d > StatHglMax ) { StatHglMax = d; StatHglLink = j; }
        }
    }
    if ( any ) StatHglSteps += 1.0;
}

/* tools/envelope_shapes.c (v1.3.1). For each closed shape whose maximum normal flow lies above
   full flow (sMax > sFull), at s = sFull + f*(sMax - sFull) for f = 0.25, 0.5, 0.75, print
     coded:  xsect_getAofS(s), what ENVELOPE's inlet area used in v1.3
     fixed:  kwmod_risingAofS(s), what it uses in v1.3.1
     ref:    an independent bisection on [0, aMax] (200 halvings)
   all as A/Afull, and the largest |fixed - ref|.
   Build: gcc -O2 -w -Isrc/solver -Isrc/solver/include tools/envelope_shapes.c src/solver/*.c -lm -o envelope_shapes */
#include <stdio.h>
#include <math.h>
#include "headers.h"
static double ref(TXsect* x, double s)
{   double lo = 0.0, hi = xsect_getAmax(x), mid; int i;
    for ( i = 0; i < 200; i++ ) { mid = 0.5*(lo+hi); if ( xsect_getSofA(x, mid) < s ) lo = mid; else hi = mid; }
    return 0.5*(lo+hi);
}
int main(void)
{   struct { const char* name; int type; double p[4]; } sh[] = {
      {"CIRCULAR", CIRCULAR, {3,0,0,0}}, {"FORCE_MAIN", FORCE_MAIN, {3,130,0,0}},
      {"EGG", EGGSHAPED, {3,0,0,0}}, {"HORSESHOE", HORSESHOE, {3,0,0,0}},
      {"GOTHIC", GOTHIC, {3,0,0,0}}, {"CATENARY", CATENARY, {3,0,0,0}},
      {"SEMIELLIPTICAL", SEMIELLIPTICAL, {3,0,0,0}}, {"BASKETHANDLE", BASKETHANDLE, {3,0,0,0}},
      {"SEMICIRCULAR", SEMICIRCULAR, {3,0,0,0}}, {"MODBASKETHANDLE", MOD_BASKET, {3,3,1,0}},
      {"RECT_ROUND", RECT_ROUND, {3,3,2,0}}, {"HORIZ_ELLIPSE", HORIZ_ELLIPSE, {2,3,0,0}},
      {"VERT_ELLIPSE", VERT_ELLIPSE, {3,2,0,0}}, {"ARCH", ARCH, {3,4,0,0}},
      {"RECT_CLOSED", RECT_CLOSED, {3,3,0,0}}, {"FILLED_CIRCULAR", FILLED_CIRCULAR, {3,0.5,0,0}} };
    int n = sizeof(sh)/sizeof(sh[0]), i; double f, worst = 0.0;
    printf("%-16s %7s %7s | f: coded / fixed / ref (A/Afull)\n", "shape", "sMax/sF", "aMax/aF");
    for ( i = 0; i < n; i++ )
    {   TXsect x; memset(&x, 0, sizeof(x));
        if ( !xsect_setParams(&x, sh[i].type, sh[i].p, 1.0) ) { printf("%-16s setParams failed\n", sh[i].name); continue; }
        if ( x.sMax <= x.sFull * (1 + 1e-9) ) { printf("%-16s %7.4f   no rising limb above full: not affected\n", sh[i].name, x.sMax/x.sFull); continue; }
        printf("%-16s %7.4f %7.4f |", sh[i].name, x.sMax/x.sFull, xsect_getAmax(&x)/x.aFull);
        for ( f = 0.25; f < 1.0; f += 0.25 )
        {   double s = x.sFull + f*(x.sMax - x.sFull), a1 = kwmod_risingAofS(&x, s), a2 = ref(&x, s);
            if ( fabs(a1 - a2)/x.aFull > worst ) worst = fabs(a1 - a2)/x.aFull;
            printf("  %.2f: %.4f / %.4f / %.4f", f, xsect_getAofS(&x, s)/x.aFull, a1/x.aFull, a2/x.aFull);
        }
        printf("\n");
    }
    printf("largest |fixed - ref| %.2e of Afull\n", worst);
    return 0;
}

/* kwswmm: the extended engine as a command-line program.
     KWSPLIT=1 KWLOOP=1 kwswmm model.inp model.rpt model.out
   KWSPLIT: 0 stock (ERROR 133), 1 HEAD, 2 CAPACITY, 3 AREA
   KWLOOP:  0 stock (ERROR 131), 1 iterate
   KWREVERSE: 0 stock (ERROR 115), 1 reverse adverse conduits as dynamic wave does
              (engine v1.2; compile with -DKW_NO_REVERSE against an older engine)
   KWFEATURES: v1.3 options, a number (sum of bits) or names separated by commas:
              INLET ENVELOPE AREA_GATE DUMMY FLAT LOOP_SCOPE WEIGHTED_CUTS AITKEN
              STRICT_KW KW_STORAGE HGL_CHECK  (compile with -DKW_NO_FEATURES before v1.3)
   KWFLAT:    "length,slope" for the FLAT option (model units; defaults 10 and 0.001)
   A variable left unset is not passed to the engine, so a ;;KW_OPTIONS line in
   the file's [OPTIONS] may set it (engine v1.3); with neither, it is off: stock
   EPA 5.2.4 behaviour. Prints swmm_getKwStats on stdout. */
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include "swmm5.h"
#ifndef KW_NO_FEATURES
static int featureBits(const char* s)
{
    static const char* W[] = { "INLET", "ENVELOPE", "AREA_GATE", "DUMMY", "FLAT", "LOOP_SCOPE",
                               "WEIGHTED_CUTS", "AITKEN", "STRICT_KW", "KW_STORAGE", "HGL_CHECK", 0 };
    char buf[512], *t; int f = 0, i;
    if ( s[0] >= '0' && s[0] <= '9' ) return atoi(s);
    strncpy(buf, s, sizeof(buf) - 1); buf[sizeof(buf) - 1] = 0;
    for ( t = strtok(buf, ", "); t; t = strtok(NULL, ", ") )
        for ( i = 0; W[i]; i++ ) if ( strcmp(t, W[i]) == 0 ) f |= 1 << i;
    return f;
}
#endif
int main(int argc, char* argv[])
{
    const char* s = getenv("KWSPLIT"); const char* l = getenv("KWLOOP");
    const char* r = getenv("KWREVERSE");
    const char* tr = getenv("KWTRANSPORT");
    double v[20];
    if ( argc < 4 ) { printf("usage: kwswmm in.inp out.rpt out.out\n"); return 1; }
    if ( s || l ) swmm_setKwOptions(s ? atoi(s) : 0, l ? atoi(l) : 0);
    if ( tr ) swmm_setTransport(atoi(tr));
#ifndef KW_NO_REVERSE
    if ( r ) swmm_setKwReverse(atoi(r));
#else
    (void)r;
#endif
#ifndef KW_NO_FEATURES
    { const char* f = getenv("KWFEATURES"); const char* fl = getenv("KWFLAT");
      if ( f ) swmm_setKwFeatures(featureBits(f));
      if ( fl ) { double a = 0, b = 0; sscanf(fl, "%lf,%lf", &a, &b); swmm_setKwFlat(a, b); } }
#endif
    int rc = swmm_open(argv[1], argv[2], argv[3]);
    if ( !rc ) rc = swmm_start(1);
    if ( !rc ) { double el = 0; do { rc = swmm_step(&el); } while ( el > 0 && !rc ); }
    swmm_end();
    swmm_getKwStats(v);
    swmm_report();
    swmm_close();
    printf("rc=%d split=%g back=%g allocs=%g maxImb=%.3g loopSteps=%g meanSweeps=%.3f maxSweeps=%g nonConv=%g maxRes=%.3g headIt=%.2f\n",
        rc, v[0], v[1], v[2], v[3], v[4], v[5], v[6], v[7], v[8], v[9]);
#ifndef KW_NO_FEATURES
    if ( getenv("KWFEATURES") || getenv("KWSTATSEX") )
    {
        swmm_getKwStatsEx(v, 20);
        printf("ex flatPass=%g flatGrade=%g flatVol=%.6g hglSteps=%g hglMax=%.4g strictN=%g strictMax=%.4g dummyNodes=%g gateFallback=%g inletLimited=%g\n",
            v[10], v[11], v[12], v[13], v[14], v[15], v[16], v[17], v[18], v[19]);
    }
#endif
    {
        double t[9];
        swmm_getTransportStats(t, 9);
        if ( t[0] > 0.0 )
            printf("transport wet=%g meanPasses=%.3f maxQfQs=%.4f surNodes=%g surPeakFt3=%.6g noRootAbove=%g noRootBelow=%g noRootOther=%g\n",
                t[1], t[2], t[3], t[4], t[5], t[6], t[7], t[8]);
    }
    return rc;
}

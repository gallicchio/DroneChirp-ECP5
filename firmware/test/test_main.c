/* test_main.c - runs every group, or those whose names contain argv[1]. */
#include <stdio.h>
#include <string.h>
#include "t.h"

int t_failures, t_checks;
const char *t_current;

extern const t_case slave_tests[], regs_tests[], lmx_tests[], pe_tests[], tmp117_tests[], app_tests[], heater_tests[],
    band_tests[], monitor_tests[], power_tests[], sensors_tests[], adc16_tests[], boot_tests[];
static const struct { const char *name; const t_case *cases; } groups[] = {
    { "slave", slave_tests }, { "regs", regs_tests }, { "lmx2572", lmx_tests }, { "pe43711", pe_tests },
    { "tmp117", tmp117_tests }, { "app", app_tests }, { "band", band_tests }, { "monitor", monitor_tests },
    { "power", power_tests }, { "sensors", sensors_tests }, { "adc16", adc16_tests }, { "boot", boot_tests },
    { "heater", heater_tests },
};

int main(int argc, char **argv)
{
    for (unsigned g = 0; g < sizeof groups / sizeof groups[0]; g++) {
        if (argc > 1 && !strstr(groups[g].name, argv[1]))
            continue;
        printf("%s\n", groups[g].name);
        for (const t_case *c = groups[g].cases; c->name; c++) {
            int f0 = t_failures, c0 = t_checks;
            t_current = c->name;
            c->fn();
            printf("  %-28s %s (%d checks)\n", c->name, t_failures == f0 ? "ok" : "FAILED", t_checks - c0);
        }
    }
    printf("%d checks, %d failures\n", t_checks, t_failures);
    return t_failures ? 1 : 0;
}

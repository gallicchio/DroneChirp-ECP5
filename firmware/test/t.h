/* t.h - a minimal test harness: CHECK records a failure and carries on; each test file registers its tests. */
#ifndef T_H
#define T_H
#include <stdio.h>

extern int t_failures, t_checks;
extern const char *t_current;

#define CHECK(cond) do { t_checks++; if (!(cond)) { t_failures++; \
    fprintf(stderr, "  FAIL %s:%d [%s] %s\n", __FILE__, __LINE__, t_current, #cond); } } while (0)
#define CHECK_EQ(a, b) do { long long _a = (long long)(a), _b = (long long)(b); t_checks++; if (_a != _b) { \
    t_failures++; fprintf(stderr, "  FAIL %s:%d [%s] %s == %s (%lld != %lld)\n", __FILE__, __LINE__, t_current, \
    #a, #b, _a, _b); } } while (0)
#define CHECK_NEAR(a, b, tol) do { double _a = (double)(a), _b = (double)(b); t_checks++; \
    if (!(_a - _b <= (tol) && _b - _a <= (tol))) { t_failures++; fprintf(stderr, \
    "  FAIL %s:%d [%s] %s ~ %s (%g vs %g, tol %g)\n", __FILE__, __LINE__, t_current, #a, #b, _a, _b, (double)(tol)); } } while (0)

typedef void (*t_fn)(void);
typedef struct { const char *name; t_fn fn; } t_case;
#define TESTS(group) const t_case group[]
#define T(fn) { #fn, fn }

#endif

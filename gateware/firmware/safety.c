/* The flash map's guard, the golden region's block protection and the watchdog's kicks (safety.h). */
#include "safety.h"
#include "hw.h"

int flash_writable(uint32_t off, uint32_t n)
{
	uint32_t lo = hw_flash_offset("firmware"), hi = hw_flash_offset("golden");
	if (n == 0 || off < lo || off >= hi)
		return 0;
	return n <= hi - off;                            /* (no addition: a range that would wrap fails here) */
}

unsigned flash_pattern_slots(void)
{
	return (hw_flash_offset("golden") - hw_flash_offset("patterns")) / 0x10000u;
}

static struct flash_prot boot_prot;
static uint32_t sr_writes;

static int read3(struct flash_prot *p)
{
	uint8_t a = 0xFF, b = 0xFF, c = 0xFF;
	int bad = hw_flash_sr_read(1, &a) | hw_flash_sr_read(2, &b) | hw_flash_sr_read(3, &c);
	p->sr1 = a; p->sr2 = b; p->sr3 = c;
	p->problems = (bad ? FPP_READ : 0) | (b & SR2_CMP ? FPP_CMP : 0) | (c & SR3_WPS ? FPP_WPS : 0) |
	              (b & SR2_QE ? 0 : FPP_NOQE) | (b & SR2_SRL ? FPP_SRL : 0);
	return bad || (a == 0xFF && b == 0xFF && c == 0xFF);   /* nothing drove MISO: no flash, or the master is stuck */
}

static int as_wanted(const struct flash_prot *p)
{
	return (p->sr1 & SR1_WRITABLE) == SR1_WANT && !(p->sr2 & SR2_CMP) && !(p->sr3 & SR3_WPS);
}

int flash_protect(int apply, struct flash_prot *out)
{
	struct flash_prot p = {0};
	if (read3(&p))
		p.state = FP_NO_FLASH;
	else if (as_wanted(&p))
		p.state = FP_WAS_SET;                        /* left alone: no write, no wear */
	else if (!apply)
		p.state = FP_WRONG;
	else if (p.sr2 & SR2_SRL)
		p.state = FP_LOCKED;                         /* nothing can be written until power-off */
	else {
		/* SR1 alone (01h with one byte: the JV leaves SR2 as it is).  SR2 only if CMP is set (it would invert the
		 * protection: everything but the golden region read-only): its other writable bits written as read, so QE
		 * stays as it is and the OTP lock bits are not set.  SR3's WPS (individual block locks) is only reported:
		 * nothing here sets it and its factory value is 0. */
		if ((p.sr1 & SR1_WRITABLE) != SR1_WANT) {
			hw_flash_sr_write(1, SR1_WANT);
			sr_writes++;
		}
		if (p.sr2 & SR2_CMP) {
			hw_flash_sr_write(2, (uint8_t)(p.sr2 & (SR2_QE | 0x38)));   /* QE and LB3-1 as read; CMP, SRL 0 */
			sr_writes++;
		}
		struct flash_prot q = {0};
		if (read3(&q))
			q.state = FP_NO_FLASH;
		else
			q.state = (q.sr1 & SR1_WRITABLE) == SR1_WANT && !(q.sr2 & SR2_CMP) ? FP_WRITTEN : FP_FAILED;
		p = q;
	}
	p.writes = sr_writes;
	if (boot_prot.state == FP_NOT_READ)
		boot_prot = p;
	if (out)
		*out = p;
	return p.state;
}

const struct flash_prot *flash_prot_boot(void) { return &boot_prot; }

void wdt_service(void)
{
	static uint32_t t_last;
	static int kicked;
	uint32_t now = hw_us();
	if (kicked && now - t_last < 100000)
		return;
	kicked = 1;
	t_last = now;
	hw_wdt_kick();
}

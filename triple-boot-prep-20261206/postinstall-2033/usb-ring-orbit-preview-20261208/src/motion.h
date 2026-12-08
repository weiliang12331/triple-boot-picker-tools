#ifndef TBUI_MOTION_H
#define TBUI_MOTION_H
#include "efi_min.h"

/* Integer Q16.16 motion. now_us is a monotonic, actual elapsed timestamp.
 * Retargeting samples the old curve first, including during key auto-repeat. */
#define TBUI_FP_ONE 65536LL
#define TBUI_ANIMATION_US 420000ULL

typedef struct {
    INT64 From;
    INT64 To;
    INT64 Current;
    UINT64 StartedUs;
    UINT64 DurationUs;
    BOOLEAN Active;
} TBUI_MOTION;

static void tbui_motion_init(TBUI_MOTION *m, INT64 value)
{
    m->From = m->To = m->Current = value;
    m->StartedUs = 0;
    m->DurationUs = TBUI_ANIMATION_US;
    m->Active = EFI_FALSE;
}

static INT64 tbui_motion_sample(TBUI_MOTION *m, UINT64 now_us)
{
    UINT64 elapsed, t, inverse, inverse_squared, inverse_cubed, ease;
    if (!m->Active) return m->Current;
    elapsed = now_us >= m->StartedUs ? now_us - m->StartedUs : 0;
    if (elapsed >= m->DurationUs || m->DurationUs == 0) {
        m->Current = m->To;
        m->Active = EFI_FALSE;
        return m->Current;
    }
    t = elapsed * (UINT64)TBUI_FP_ONE / m->DurationUs;
    inverse = (UINT64)TBUI_FP_ONE - t;
    inverse_squared = inverse * inverse / (UINT64)TBUI_FP_ONE;
    inverse_cubed = inverse_squared * inverse / (UINT64)TBUI_FP_ONE;
    ease = t*t/(UINT64)TBUI_FP_ONE;
    ease = ease*(3*(UINT64)TBUI_FP_ONE-2*t)/(UINT64)TBUI_FP_ONE; /* smoothstep: no abrupt first-frame leap */
    (void)inverse_cubed;
    m->Current = m->From + (m->To - m->From) * (INT64)ease / TBUI_FP_ONE;
    return m->Current;
}

static void tbui_motion_retarget(TBUI_MOTION *m, INT64 target, UINT64 now_us)
{
    tbui_motion_sample(m, now_us);
    m->From = m->Current;
    m->To = target;
    m->StartedUs = now_us;
    m->DurationUs = TBUI_ANIMATION_US;
    m->Active = m->From != m->To;
}

#endif

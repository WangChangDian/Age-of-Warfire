#import "WarfireIOSLifecyclePolicy.h"

BOOL WarfireShouldTriggerLaunchTimeout(
    NSString *state,
    NSTimeInterval launchRequestedAt,
    NSTimeInterval now,
    BOOL stopRequested
) {
    return [state isEqualToString:@"LAUNCHING"] && launchRequestedAt > 0 && !stopRequested
        && (now - launchRequestedAt) >= 10.0;
}

BOOL WarfireShouldTriggerCloseTimeout(
    BOOL stopRequested,
    NSTimeInterval stopRequestedAt,
    NSTimeInterval now,
    BOOL closeTimeoutReported
) {
    return stopRequested && !closeTimeoutReported && (now - stopRequestedAt) >= 3.0;
}

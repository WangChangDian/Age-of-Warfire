#import <Foundation/Foundation.h>

NS_ASSUME_NONNULL_BEGIN

BOOL WarfireShouldTriggerLaunchTimeout(
    NSString *state,
    NSTimeInterval launchRequestedAt,
    NSTimeInterval now,
    BOOL stopRequested
);

BOOL WarfireShouldTriggerCloseTimeout(
    BOOL stopRequested,
    NSTimeInterval stopRequestedAt,
    NSTimeInterval now,
    BOOL closeTimeoutReported
);

NS_ASSUME_NONNULL_END

#import <Foundation/Foundation.h>
#import "WarfireIOSLifecyclePolicy.h"

static void require(BOOL condition, NSString *label) {
    if (!condition) {
        fprintf(stderr, "IOS LIFECYCLE POLICY TEST FAILED: %s\n", label.UTF8String);
        exit(1);
    }
}

int main(void) {
    @autoreleasepool {
        require(!WarfireShouldTriggerLaunchTimeout(@"LAUNCHING", 100.0, 109.9, NO), @"launch 9.9s must not timeout");
        require(WarfireShouldTriggerLaunchTimeout(@"LAUNCHING", 100.0, 110.0, NO), @"launch 10.0s must timeout");
        require(!WarfireShouldTriggerLaunchTimeout(@"PAUSED", 100.0, 120.0, NO), @"paused launch must not timeout");
        require(!WarfireShouldTriggerLaunchTimeout(@"LAUNCHING", 100.0, 120.0, YES), @"closing launch must not timeout twice");
        require(!WarfireShouldTriggerCloseTimeout(YES, 200.0, 202.9, NO), @"close 2.9s must not timeout");
        require(WarfireShouldTriggerCloseTimeout(YES, 200.0, 203.0, NO), @"close 3.0s must timeout");
        require(!WarfireShouldTriggerCloseTimeout(YES, 200.0, 210.0, YES), @"close timeout must report once");
        require(!WarfireShouldTriggerCloseTimeout(NO, 200.0, 210.0, NO), @"idle close must not timeout");
        puts("IOS LIFECYCLE POLICY TESTS PASSED");
    }
    return 0;
}

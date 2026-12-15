#import <UIKit/UIKit.h>

NS_ASSUME_NONNULL_BEGIN

/// Objective-C bridge kept behind a small Swift facade. It owns the
/// GDTViewController lifetime, event file polling and the explicit app exit.
@interface WarfireIOSGodotBridge : NSObject

+ (instancetype)shared;

- (BOOL)startEngine;
- (void)prepareLaunch:(NSString *)configJson mode:(NSString *)mode ticket:(NSString *)ticket;
- (BOOL)presentGame;
- (void)dismissGame;
- (void)requestStopMatch:(NSString *)reason;
- (void)pauseGame;
- (void)resumeGame;
- (BOOL)isCloseRetryPending;
- (BOOL)isDevelopmentQaEnabled;
- (NSString *)pollEventJson;
- (NSString *)runtimeInfoJson;
- (void)exitApp;

@end

NS_ASSUME_NONNULL_END

#import "WarfireIOSGodotBridge.h"
#import "godot_app_delegate_apple_embedded.h"
#import "godot_app_delegate_service_apple_embedded.h"
#import "godot_view_controller.h"
#import "WarfireIOSLifecyclePolicy.h"
#import "WarfireIOSQaPolicy.h"

#import <objc/runtime.h>
#import <stdlib.h>

// The exported Godot embedding framework does not vendor GDTView's public
// header. Declare the linker-provided class interface here so the bridge can
// call only the documented rendering methods.
@interface GDTView : UIView
@end

@interface GDTView (WarfireRuntimeControl)
- (void)startRendering;
- (void)stopRendering;
@end

// GDTAppDelegateService conforms to UIWindowSceneDelegate in its public
// header, but the base implementation does not provide the optional window
// accessor. Provide the concrete storage expected by the embedding service
// before registering the service with GDTAppDelegate.
@interface WarfireIOSGodotAppDelegateService : GDTAppDelegateService
@property(nonatomic, strong, nullable) UIWindow *window;
@end

@implementation WarfireIOSGodotAppDelegateService
@synthesize window = _hostWindow;
@end

static char WarfireAppDelegateWindowKey;

static UIWindow *WarfirePreferredKeyWindow(void) {
    for (UIScene *scene in UIApplication.sharedApplication.connectedScenes) {
        if (![scene isKindOfClass:UIWindowScene.class]) {
            continue;
        }
        UIWindowScene *windowScene = (UIWindowScene *)scene;
        for (UIWindow *candidate in windowScene.windows) {
            if (candidate.isKeyWindow) {
                return candidate;
            }
        }
    }
    return UIApplication.sharedApplication.windows.firstObject;
}

static UIWindow *WarfireHostAppDelegateWindow(id self, SEL _cmd) {
    UIWindow *stored = objc_getAssociatedObject(self, &WarfireAppDelegateWindowKey);
    return stored != nil ? stored : WarfirePreferredKeyWindow();
}

static void WarfireHostAppDelegateSetWindow(id self, SEL _cmd, UIWindow *window) {
    objc_setAssociatedObject(self, &WarfireAppDelegateWindowKey, window, OBJC_ASSOCIATION_RETAIN_NONATOMIC);
}

// Scene-based uni-app x hosts keep the key window on a UISceneDelegate and use
// an AppDelegate without UIApplicationDelegate's optional window accessor.
// Godot Apple Embedded still expects [UIApplication.sharedApplication.delegate
// window], so add a public-runtime compatibility accessor when it is absent.
static void WarfireEnsureHostAppDelegateWindowAccessor(void) {
    id appDelegate = UIApplication.sharedApplication.delegate;
    if (appDelegate == nil) {
        return;
    }
    Class delegateClass = object_getClass(appDelegate);
    if (!class_respondsToSelector(delegateClass, @selector(window))) {
        class_addMethod(delegateClass, @selector(window), (IMP)WarfireHostAppDelegateWindow, "@@:");
    }
    if (!class_respondsToSelector(delegateClass, @selector(setWindow:))) {
        class_addMethod(delegateClass, @selector(setWindow:), (IMP)WarfireHostAppDelegateSetWindow, "v@:@");
    }
}

static NSString *WarfireDocumentPath(NSString *name) {
    NSString *documents = NSSearchPathForDirectoriesInDomains(NSDocumentDirectory, NSUserDomainMask, YES).firstObject;
    return [documents stringByAppendingPathComponent:name];
}

static UIViewController *WarfireTopViewController(void) {
    UIWindow *window = UIApplication.sharedApplication.windows.firstObject;
    if (window == nil) {
        for (UIScene *scene in UIApplication.sharedApplication.connectedScenes) {
            if (![scene isKindOfClass:UIWindowScene.class]) {
                continue;
            }
            for (UIWindow *candidate in ((UIWindowScene *)scene).windows) {
                if (candidate.isKeyWindow) {
                    window = candidate;
                    break;
                }
            }
        }
    }
    UIViewController *controller = window.rootViewController;
    while (controller.presentedViewController != nil) {
        controller = controller.presentedViewController;
    }
    return controller;
}

@interface WarfireIOSGodotBridge ()
@property(nonatomic, strong, nullable) WarfireIOSGodotAppDelegateService *service;
@property(nonatomic, strong, nullable) GDTViewController *viewController;
@property(nonatomic, strong) NSMutableArray<NSString *> *events;
@property(nonatomic, strong, nullable) NSTimer *lifecycleTimer;
@property(nonatomic, assign) BOOL engineStarted;
@property(nonatomic, assign) BOOL gameVisible;
@property(nonatomic, assign) BOOL exitedQueued;
@property(nonatomic, assign) BOOL stopRequested;
@property(nonatomic, assign) BOOL dismissing;
@property(nonatomic, assign) NSUInteger nextEventId;
@property(nonatomic, assign) NSUInteger eventOffset;
@property(nonatomic, assign) NSUInteger controlOffset;
@property(nonatomic, assign) NSTimeInterval stopRequestedAt;
@property(nonatomic, assign) NSTimeInterval launchRequestedAt;
@property(nonatomic, assign) BOOL closeTimeoutReported;
@property(nonatomic, assign) BOOL closeRetryPending;
@property(nonatomic, assign) NSUInteger closeRetryCount;
@property(nonatomic, assign) BOOL developmentQaEvaluated;
@property(nonatomic, assign) BOOL developmentQaEnabled;
@property(nonatomic, copy) NSString *pendingStopReason;
@property(nonatomic, strong, nullable) UIView *closeRetryOverlay;
@property(nonatomic, strong, nullable) UILabel *closeRetryTitleLabel;
@property(nonatomic, strong, nullable) UIButton *closeRetryButton;
@property(nonatomic, copy) NSString *eventPath;
@property(nonatomic, copy) NSString *controlPath;
@property(nonatomic, copy) NSString *commandPath;
@property(nonatomic, copy) NSString *launchPath;
@property(nonatomic, copy) NSString *state;
@property(nonatomic, copy) NSString *matchId;
@property(nonatomic, copy) NSString *engineError;
- (void)showCloseRetryOverlayWithMessage:(NSString *)message;
- (void)hideCloseRetryOverlay;
- (void)retryCloseFromOverlay;
@end

@implementation WarfireIOSGodotBridge

+ (instancetype)shared {
    static WarfireIOSGodotBridge *instance;
    static dispatch_once_t onceToken;
    dispatch_once(&onceToken, ^{
        instance = [WarfireIOSGodotBridge new];
    });
    return instance;
}

- (instancetype)init {
    self = [super init];
    if (self) {
        _events = [NSMutableArray array];
        _state = @"IDLE";
        _matchId = @"";
        _nextEventId = 1;
        [self configureRuntimePathsIfNeeded];
    }
    return self;
}

- (void)configureRuntimePathsIfNeeded {
    if (self.eventPath.length == 0) {
        self.eventPath = WarfireDocumentPath(@"warfire_runtime_events.jsonl");
    }
    if (self.controlPath.length == 0) {
        self.controlPath = WarfireDocumentPath(@"warfire_runtime_control.jsonl");
    }
    if (self.commandPath.length == 0) {
        self.commandPath = WarfireDocumentPath(@"warfire_runtime_commands.jsonl");
    }
    if (self.launchPath.length == 0) {
        self.launchPath = WarfireDocumentPath(@"warfire_runtime_launch.json");
    }
    NSFileManager *manager = NSFileManager.defaultManager;
    for (NSString *path in @[self.eventPath, self.controlPath, self.commandPath, self.launchPath]) {
        if (![manager fileExistsAtPath:path]) {
            [manager createFileAtPath:path contents:[NSData data] attributes:nil];
        }
    }
    setenv("WARFIRE_IOS_ENGINE_RESIDENT", "1", 1);
    setenv("WARFIRE_IOS_EVENT_FILE", self.eventPath.UTF8String ?: "", 1);
    setenv("WARFIRE_IOS_CONTROL_FILE", self.controlPath.UTF8String ?: "", 1);
    setenv("WARFIRE_IOS_COMMAND_FILE", self.commandPath.UTF8String ?: "", 1);
    setenv("WARFIRE_IOS_LAUNCH_FILE", self.launchPath.UTF8String ?: "", 1);
}

- (BOOL)startEngine {
    @synchronized (self) {
        [self configureRuntimePathsIfNeeded];
        if (self.engineStarted) {
            return YES;
        }
        WarfireEnsureHostAppDelegateWindowAccessor();
        [[NSData data] writeToFile:self.commandPath options:NSDataWritingAtomic error:nil];
        WarfireIOSGodotAppDelegateService *service = self.service;
        if (service == nil) {
            service = [WarfireIOSGodotAppDelegateService new];
            self.service = service;
            [GDTAppDelegate addService:service];
        }
        UIWindow *keyWindow = nil;
        for (UIScene *scene in UIApplication.sharedApplication.connectedScenes) {
            if (![scene isKindOfClass:UIWindowScene.class]) continue;
            for (UIWindow *candidate in ((UIWindowScene *)scene).windows) {
                if (candidate.isKeyWindow) {
                    keyWindow = candidate;
                    break;
                }
            }
            if (keyWindow != nil) break;
        }
        if (keyWindow != nil) {
            service.window = keyWindow;
        }
        BOOL result = [service application:UIApplication.sharedApplication didFinishLaunchingWithOptions:nil];
        self.engineStarted = result;
        self.engineError = result ? @"" : @"ENGINE_INIT_FAILED";
        self.state = @"IDLE";
        NSLog(@"WarfireIOSGodotBridge engineStarted=%@", result ? @"true" : @"false");
        return result;
    }
}

- (void)prepareLaunch:(NSString *)configJson mode:(NSString *)mode ticket:(NSString *)ticket {
    @synchronized (self) {
        [self configureRuntimePathsIfNeeded];
        [[NSData data] writeToFile:self.eventPath options:NSDataWritingAtomic error:nil];
        [[NSData data] writeToFile:self.controlPath options:NSDataWritingAtomic error:nil];
        self.eventOffset = 0;
        self.controlOffset = 0;
        [self.events removeAllObjects];
        self.exitedQueued = NO;
        self.stopRequested = NO;
        self.dismissing = NO;
        self.stopRequestedAt = 0;
        self.launchRequestedAt = 0;
        self.closeTimeoutReported = NO;
        self.closeRetryPending = NO;
        self.closeRetryCount = 0;
        self.pendingStopReason = @"";
        [self hideCloseRetryOverlay];
        self.nextEventId = 1;
        self.gameVisible = NO;
        self.state = @"LAUNCHING";
        self.matchId = @"";
        setenv("WARFIRE_IOS_LAUNCH_CONFIG", configJson.UTF8String ?: "", 1);
        setenv("WARFIRE_IOS_LAUNCH_MODE", mode.UTF8String ?: "LOCAL", 1);
        setenv("WARFIRE_IOS_LAUNCH_TICKET", ticket.UTF8String ?: "", 1);
        NSDictionary *launch = @{
            @"configJson": configJson ?: @"",
            @"mode": mode ?: @"LOCAL",
            @"ticket": ticket ?: @"",
        };
        NSData *launchData = [NSJSONSerialization dataWithJSONObject:launch options:0 error:nil];
        [launchData writeToFile:self.launchPath options:NSDataWritingAtomic error:nil];
        NSData *configData = [configJson dataUsingEncoding:NSUTF8StringEncoding];
        NSDictionary *config = configData == nil ? nil : [NSJSONSerialization JSONObjectWithData:configData options:0 error:nil];
        if ([config isKindOfClass:NSDictionary.class]) {
            self.matchId = [config[@"matchId"] isKindOfClass:NSString.class] ? config[@"matchId"] : @"";
        }
    }
}

- (BOOL)writeCommand:(NSString *)type reason:(NSString *)reason {
    NSDictionary *command = @{@"type": type ?: @"", @"reason": reason ?: @""};
    NSData *data = [NSJSONSerialization dataWithJSONObject:command options:0 error:nil];
    if (data == nil) {
        return NO;
    }
    NSMutableData *line = [NSMutableData dataWithData:data];
    [line appendBytes:"\n" length:1];
    NSFileHandle *handle = [NSFileHandle fileHandleForWritingAtPath:self.commandPath];
    if (handle == nil) {
        return NO;
    }
    @try {
        [handle seekToEndOfFile];
        [handle writeData:line];
        [handle closeFile];
        return YES;
    } @catch (NSException *exception) {
        NSLog(@"WarfireIOSGodotBridge command write failed: %@", exception);
        return NO;
    }
}

- (BOOL)presentGame {
    @synchronized (self) {
        if (!self.engineStarted) {
            return NO;
        }
        if (self.gameVisible && self.viewController.presentingViewController != nil) {
            return YES;
        }
        UIViewController *presenter = WarfireTopViewController();
        if (presenter == nil) {
            self.state = @"IDLE";
            return NO;
        }
        WarfireEnsureHostAppDelegateWindowAccessor();
        if (presenter.view.window != nil) {
            self.service.window = presenter.view.window;
        }
        if (![self writeCommand:@"START_MATCH" reason:@"LAUNCH"]) {
            self.state = @"IDLE";
            return NO;
        }
        GDTViewController *controller = [GDTViewController new];
        controller.modalPresentationStyle = UIModalPresentationFullScreen;
        self.viewController = controller;
        GDTAppDelegateService.viewController = controller;
        self.gameVisible = YES;
        self.state = @"LAUNCHING";
        self.launchRequestedAt = NSDate.date.timeIntervalSince1970;
        [self startLifecycleMonitor];
        [presenter presentViewController:controller animated:YES completion:^{
            [controller.godotView startRendering];
        }];
        return YES;
    }
}

- (void)requestStopMatch:(NSString *)reason {
    @synchronized (self) {
        if (self.dismissing) {
            return;
        }
        if (self.stopRequested) {
            return;
        }
        if (self.pendingStopReason.length == 0) {
            self.pendingStopReason = reason.length > 0 ? reason : @"USER_EXIT";
        }
        self.stopRequested = YES;
        self.stopRequestedAt = NSDate.date.timeIntervalSince1970;
        self.closeTimeoutReported = NO;
        self.state = @"CLOSING";
        [self drainEventFile];
        [self writeCommand:@"PAUSE_MATCH" reason:@"CLOSE_REQUESTED"];
        if (![self writeCommand:@"STOP_MATCH" reason:self.pendingStopReason]) {
            self.stopRequested = NO;
            self.state = @"PAUSED";
            [self.viewController.godotView stopRendering];
            self.closeRetryPending = YES;
            [self enqueueNativeEvent:@"ERROR" reason:@"STOP_FAILED" payload:@{@"code": @"STOP_FAILED"}];
            [self showCloseRetryOverlayWithMessage:@"返回大厅请求未送达，比赛已冻结"];
        }
    }
}

- (void)showCloseRetryOverlayWithMessage:(NSString *)message {
    GDTViewController *controller = self.viewController;
    UIView *hostView = controller.view;
    if (hostView == nil) {
        return;
    }
    self.closeRetryPending = YES;
    if (self.closeRetryOverlay == nil) {
        UIView *overlay = [[UIView alloc] initWithFrame:hostView.bounds];
        overlay.autoresizingMask = UIViewAutoresizingFlexibleWidth | UIViewAutoresizingFlexibleHeight;
        overlay.backgroundColor = [UIColor colorWithWhite:0.0 alpha:0.78];
        overlay.accessibilityViewIsModal = YES;
        overlay.accessibilityLabel = @"返回大厅超时";

        UIStackView *stack = [[UIStackView alloc] init];
        stack.translatesAutoresizingMaskIntoConstraints = NO;
        stack.axis = UILayoutConstraintAxisVertical;
        stack.alignment = UIStackViewAlignmentCenter;
        stack.spacing = 16.0;

        UILabel *title = [[UILabel alloc] init];
        title.textColor = UIColor.whiteColor;
        title.font = [UIFont systemFontOfSize:22.0 weight:UIFontWeightSemibold];
        title.textAlignment = NSTextAlignmentCenter;
        title.numberOfLines = 0;
        title.accessibilityIdentifier = @"warfire.closeRetry.title";

        UILabel *detail = [[UILabel alloc] init];
        detail.text = @"比赛 Tick、音频与网络保持冻结。请重试安全停止。";
        detail.textColor = [UIColor colorWithWhite:0.86 alpha:1.0];
        detail.font = [UIFont systemFontOfSize:14.0 weight:UIFontWeightRegular];
        detail.textAlignment = NSTextAlignmentCenter;
        detail.numberOfLines = 0;

        UIButton *button = [UIButton buttonWithType:UIButtonTypeSystem];
        button.accessibilityIdentifier = @"warfire.closeRetry.button";
        [button setTitle:@"重试返回大厅" forState:UIControlStateNormal];
        [button setTitleColor:UIColor.whiteColor forState:UIControlStateNormal];
        button.titleLabel.font = [UIFont systemFontOfSize:17.0 weight:UIFontWeightSemibold];
        button.backgroundColor = [UIColor colorWithRed:0.72 green:0.22 blue:0.18 alpha:1.0];
        button.layer.cornerRadius = 10.0;
        button.contentEdgeInsets = UIEdgeInsetsMake(12.0, 24.0, 12.0, 24.0);
        [button addTarget:self action:@selector(retryCloseFromOverlay) forControlEvents:UIControlEventTouchUpInside];

        [stack addArrangedSubview:title];
        [stack addArrangedSubview:detail];
        [stack addArrangedSubview:button];
        [overlay addSubview:stack];
        [NSLayoutConstraint activateConstraints:@[
            [stack.centerXAnchor constraintEqualToAnchor:overlay.centerXAnchor],
            [stack.centerYAnchor constraintEqualToAnchor:overlay.centerYAnchor],
            [stack.leadingAnchor constraintGreaterThanOrEqualToAnchor:overlay.leadingAnchor constant:24.0],
            [stack.trailingAnchor constraintLessThanOrEqualToAnchor:overlay.trailingAnchor constant:-24.0],
            [button.widthAnchor constraintGreaterThanOrEqualToConstant:180.0],
        ]];
        self.closeRetryOverlay = overlay;
        self.closeRetryTitleLabel = title;
        self.closeRetryButton = button;
        [hostView addSubview:overlay];
    }
    self.closeRetryTitleLabel.text = message;
    self.closeRetryButton.enabled = YES;
    self.closeRetryOverlay.hidden = NO;
    [hostView bringSubviewToFront:self.closeRetryOverlay];
}

- (void)hideCloseRetryOverlay {
    self.closeRetryOverlay.hidden = YES;
}

- (void)retryCloseFromOverlay {
    NSString *reason = nil;
    @synchronized (self) {
        if (!self.closeRetryPending || self.stopRequested || self.dismissing) {
            return;
        }
        self.closeRetryCount += 1;
        reason = self.pendingStopReason.length > 0 ? self.pendingStopReason : @"USER_EXIT";
        self.closeRetryButton.enabled = NO;
        self.closeRetryTitleLabel.text = @"正在重试返回大厅…";
        NSLog(@"WarfireIOSGodotBridge CLOSE_RETRY count=%lu", (unsigned long)self.closeRetryCount);
    }
    [self requestStopMatch:reason];
}

- (void)dismissGame {
    [self requestStopMatch:@"USER_EXIT"];
}

- (void)pauseGame {
    @synchronized (self) {
        if (![self.state isEqualToString:@"RUNNING"] && ![self.state isEqualToString:@"LAUNCHING"]) {
            return;
        }
        self.state = @"PAUSED";
        [self writeCommand:@"PAUSE_MATCH" reason:@"APP_BACKGROUND"];
    }
}

- (void)resumeGame {
    @synchronized (self) {
        if (![self.state isEqualToString:@"PAUSED"] || self.closeRetryPending) {
            return;
        }
        [self.viewController.godotView startRendering];
        self.state = @"RUNNING";
        [self writeCommand:@"RESUME_MATCH" reason:@"APP_FOREGROUND"];
    }
}

- (BOOL)isCloseRetryPending {
    @synchronized (self) {
        return self.closeRetryPending;
    }
}

- (BOOL)isDevelopmentQaEnabled {
    @synchronized (self) {
        if (!self.developmentQaEvaluated) {
            self.developmentQaEvaluated = YES;
            self.developmentQaEnabled = WarfireEmbeddedProvisioningProfileAllowsDebugging(NSBundle.mainBundle);
            NSLog(@"WarfireIOSGodotBridge developmentQa=%@", self.developmentQaEnabled ? @"true" : @"false");
        }
        return self.developmentQaEnabled;
    }
}

- (void)startLifecycleMonitor {
    [self.lifecycleTimer invalidate];
    __weak typeof(self) weakSelf = self;
    NSTimer *timer = [NSTimer timerWithTimeInterval:0.05 repeats:YES block:^(NSTimer *unusedTimer) {
        [weakSelf lifecycleTick];
    }];
    self.lifecycleTimer = timer;
    [[NSRunLoop mainRunLoop] addTimer:timer forMode:NSRunLoopCommonModes];
}

- (void)stopLifecycleMonitor {
    [self.lifecycleTimer invalidate];
    self.lifecycleTimer = nil;
}

- (void)lifecycleTick {
    @synchronized (self) {
        [self pollControlFile];
        NSTimeInterval now = NSDate.date.timeIntervalSince1970;
        if (WarfireShouldTriggerLaunchTimeout(self.state, self.launchRequestedAt, now, self.stopRequested)) {
            [self enqueueNativeEvent:@"ERROR" reason:@"LAUNCH_TIMEOUT" payload:@{@"code": @"LAUNCH_TIMEOUT"}];
            [self requestStopMatch:@"LAUNCH_TIMEOUT"];
        }
        if (!self.dismissing && WarfireShouldTriggerCloseTimeout(self.stopRequested, self.stopRequestedAt, now, self.closeTimeoutReported)) {
            self.closeTimeoutReported = YES;
            self.stopRequested = NO;
            self.state = @"PAUSED";
            self.closeRetryPending = YES;
            [self.viewController.godotView stopRendering];
            [self enqueueNativeEvent:@"ERROR" reason:@"CLOSE_TIMEOUT" payload:@{@"code": @"CLOSE_TIMEOUT"}];
            [self showCloseRetryOverlayWithMessage:@"返回大厅超时，比赛已冻结"];
            NSLog(@"WarfireIOSGodotBridge CLOSE_TIMEOUT; view kept paused for retry");
        }
    }
}

- (NSArray<NSString *> *)readNewCompleteLinesAtPath:(NSString *)path offset:(NSUInteger *)offset {
    if (path.length == 0) {
        return @[];
    }
    NSData *data = [NSData dataWithContentsOfFile:path];
    if (data.length <= *offset) {
        return @[];
    }
    NSUInteger remaining = data.length - *offset;
    NSRange searchRange = NSMakeRange(*offset, remaining);
    NSRange newline = [data rangeOfData:[NSData dataWithBytes:"\n" length:1] options:0 range:searchRange];
    if (newline.location == NSNotFound) {
        return @[];
    }
    NSUInteger consumedLength = NSMaxRange(newline) - *offset;
    NSData *complete = [data subdataWithRange:NSMakeRange(*offset, consumedLength)];
    *offset = NSMaxRange(newline);
    NSString *text = [[NSString alloc] initWithData:complete encoding:NSUTF8StringEncoding];
    if (text == nil) {
        return @[];
    }
    NSMutableArray<NSString *> *lines = [NSMutableArray array];
    for (NSString *line in [text componentsSeparatedByCharactersInSet:NSCharacterSet.newlineCharacterSet]) {
        if (line.length > 0) {
            [lines addObject:line];
        }
    }
    return lines;
}

- (void)drainEventFile {
    NSArray<NSString *> *lines = [self readNewCompleteLinesAtPath:self.eventPath offset:&_eventOffset];
    for (NSString *line in lines) {
        NSData *data = [line dataUsingEncoding:NSUTF8StringEncoding];
        NSDictionary *event = data == nil ? nil : [NSJSONSerialization JSONObjectWithData:data options:0 error:nil];
        if (![event isKindOfClass:NSDictionary.class]) {
            continue;
        }
        NSString *type = [event[@"type"] isKindOfClass:NSString.class] ? event[@"type"] : @"";
        if ([type isEqualToString:@"LAUNCHED"] && !self.stopRequested) {
            self.launchRequestedAt = 0;
            if (![self.state isEqualToString:@"PAUSED"]) {
                self.state = @"RUNNING";
            }
            self.engineError = @"";
        } else if ([type isEqualToString:@"ERROR"]) {
            self.state = @"IDLE";
            NSString *reason = [event[@"reason"] isKindOfClass:NSString.class] ? event[@"reason"] : @"ENGINE_ERROR";
            self.engineError = reason;
        }
        [self.events addObject:line];
    }
}

- (void)pollControlFile {
    NSArray<NSString *> *lines = [self readNewCompleteLinesAtPath:self.controlPath offset:&_controlOffset];
    for (NSString *line in lines) {
        NSData *data = [line dataUsingEncoding:NSUTF8StringEncoding];
        NSDictionary *control = data == nil ? nil : [NSJSONSerialization JSONObjectWithData:data options:0 error:nil];
        if (![control isKindOfClass:NSDictionary.class]) {
            continue;
        }
        NSString *type = [control[@"type"] isKindOfClass:NSString.class] ? control[@"type"] : @"";
        NSString *reason = [control[@"reason"] isKindOfClass:NSString.class] ? control[@"reason"] : @"";
        if ([type isEqualToString:@"CLOSE_REQUEST"]) {
            [self requestStopMatch:reason.length > 0 ? reason : @"USER_EXIT"];
        } else if ([type isEqualToString:@"MATCH_STOPPED"]) {
            [self finishDismissWithReason:reason.length > 0 ? reason : @"USER_EXIT"];
        } else if ([type isEqualToString:@"STOP_FAILED"]) {
            self.stopRequested = NO;
            self.state = @"PAUSED";
            self.closeRetryPending = YES;
            [self.viewController.godotView stopRendering];
            [self enqueueNativeEvent:@"ERROR" reason:reason.length > 0 ? reason : @"STOP_FAILED" payload:@{@"code": @"STOP_FAILED"}];
            [self showCloseRetryOverlayWithMessage:@"停止对局失败，比赛已冻结"];
        } else if ([type isEqualToString:@"PAUSED"]) {
            if (!self.stopRequested && [self.state isEqualToString:@"PAUSED"]) {
                [self.viewController.godotView stopRendering];
            }
        } else if ([type isEqualToString:@"RESUMED"]) {
            if (!self.stopRequested && !self.closeRetryPending) {
                self.state = @"RUNNING";
            }
        }
    }
}

- (void)finishDismissWithReason:(NSString *)reason {
    @synchronized (self) {
        if (self.dismissing) {
            return;
        }
        self.dismissing = YES;
        self.stopRequested = NO;
        self.closeRetryPending = NO;
        [self hideCloseRetryOverlay];
        GDTViewController *controller = self.viewController;
        if (controller == nil || controller.presentingViewController == nil) {
            [self finalizeDismissWithReason:reason];
            return;
        }
        [controller.godotView stopRendering];
        [controller dismissViewControllerAnimated:YES completion:^{
            [self finalizeDismissWithReason:reason];
        }];
    }
}

- (void)finalizeDismissWithReason:(NSString *)reason {
    @synchronized (self) {
        [self stopLifecycleMonitor];
        [self drainEventFile];
        self.viewController = nil;
        GDTAppDelegateService.viewController = nil;
        self.closeRetryOverlay = nil;
        self.closeRetryTitleLabel = nil;
        self.closeRetryButton = nil;
        self.gameVisible = NO;
        self.dismissing = NO;
        self.pendingStopReason = @"";
        self.state = @"IDLE";
        if (!self.exitedQueued) {
            self.exitedQueued = YES;
            [self enqueueNativeEvent:@"EXITED" reason:reason.length > 0 ? reason : @"USER_EXIT" payload:@{}];
        }
    }
}

- (void)enqueueNativeEvent:(NSString *)type reason:(NSString *)reason payload:(NSDictionary *)payload {
    NSData *payloadData = [NSJSONSerialization dataWithJSONObject:payload ?: @{} options:0 error:nil];
    NSString *payloadJson = payloadData == nil ? @"{}" : [[NSString alloc] initWithData:payloadData encoding:NSUTF8StringEncoding] ?: @"{}";
    NSDictionary *event = @{
        @"eventId": [NSString stringWithFormat:@"native-%lu", (unsigned long)self.nextEventId++],
        @"type": type ?: @"ERROR",
        @"matchId": self.matchId ?: @"",
        @"reason": reason ?: @"",
        @"tick": @0,
        @"payloadJson": payloadJson,
    };
    NSData *data = [NSJSONSerialization dataWithJSONObject:event options:0 error:nil];
    if (data != nil) {
        NSString *line = [[NSString alloc] initWithData:data encoding:NSUTF8StringEncoding];
        if (line.length > 0) {
            [self.events addObject:line];
        }
    }
}

- (NSString *)pollEventJson {
    @synchronized (self) {
        if (self.gameVisible) {
            [self pollControlFile];
        }
        [self drainEventFile];
        if (self.events.count == 0) {
            return @"";
        }
        NSString *event = self.events.firstObject;
        [self.events removeObjectAtIndex:0];
        return event;
    }
}

- (NSString *)runtimeInfoJson {
    BOOL developmentQaEnabled = [self isDevelopmentQaEnabled];
    @synchronized (self) {
        NSDictionary *info = @{
            @"platform": @"ios",
            @"engineVersion": self.engineStarted ? @"4.8" : @"unavailable",
            @"contractVersion": @1,
            @"state": self.state ?: @"IDLE",
            @"bridgeCallCount": @0,
            @"engineError": self.engineError ?: @"",
            @"closeRetryPending": @(self.closeRetryPending),
            @"developmentQaEnabled": @(developmentQaEnabled),
        };
        NSData *data = [NSJSONSerialization dataWithJSONObject:info options:0 error:nil];
        return [[NSString alloc] initWithData:data encoding:NSUTF8StringEncoding] ?: @"{}";
    }
}

- (void)exitApp {
    self.state = @"CLOSING";
    exit(EXIT_SUCCESS);
}

@end

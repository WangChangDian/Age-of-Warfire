#import <Foundation/Foundation.h>

NS_ASSUME_NONNULL_BEGIN

/// Returns YES only when an embedded provisioning profile grants
/// `get-task-allow`, which identifies a development-signed QA build.
BOOL WarfireProvisioningProfileDataAllowsDebugging(NSData *profileData);

/// Reads `embedded.mobileprovision` from the supplied bundle without invoking
/// private Security APIs. Missing or malformed profiles fail closed.
BOOL WarfireEmbeddedProvisioningProfileAllowsDebugging(NSBundle *bundle);

NS_ASSUME_NONNULL_END

#import "WarfireIOSQaPolicy.h"

NS_ASSUME_NONNULL_BEGIN

BOOL WarfireProvisioningProfileDataAllowsDebugging(NSData *profileData) {
    if (profileData.length == 0) {
        return NO;
    }
    NSData *startMarker = [@"<?xml" dataUsingEncoding:NSUTF8StringEncoding];
    NSData *endMarker = [@"</plist>" dataUsingEncoding:NSUTF8StringEncoding];
    NSRange initialRange = NSMakeRange(0, profileData.length);
    NSRange startRange = [profileData rangeOfData:startMarker options:0 range:initialRange];
    if (startRange.location == NSNotFound) {
        return NO;
    }
    NSRange searchRange = NSMakeRange(NSMaxRange(startRange), profileData.length - NSMaxRange(startRange));
    NSRange endRange = [profileData rangeOfData:endMarker options:NSDataSearchBackwards range:searchRange];
    if (endRange.location == NSNotFound) {
        return NO;
    }
    NSUInteger plistLength = NSMaxRange(endRange) - startRange.location;
    NSData *plistData = [profileData subdataWithRange:NSMakeRange(startRange.location, plistLength)];
    id propertyList = [NSPropertyListSerialization propertyListWithData:plistData
                                                                options:NSPropertyListImmutable
                                                                 format:nil
                                                                  error:nil];
    if (![propertyList isKindOfClass:NSDictionary.class]) {
        return NO;
    }
    NSDictionary *profile = (NSDictionary *)propertyList;
    id entitlementsValue = profile[@"Entitlements"];
    if (![entitlementsValue isKindOfClass:NSDictionary.class]) {
        return NO;
    }
    id getTaskAllow = ((NSDictionary *)entitlementsValue)[@"get-task-allow"];
    return [getTaskAllow respondsToSelector:@selector(boolValue)] && [getTaskAllow boolValue];
}

BOOL WarfireEmbeddedProvisioningProfileAllowsDebugging(NSBundle *bundle) {
    NSString *profilePath = [bundle pathForResource:@"embedded" ofType:@"mobileprovision"];
    if (profilePath.length == 0) {
        profilePath = [bundle.bundlePath stringByAppendingPathComponent:@"embedded.mobileprovision"];
    }
    NSData *profileData = [NSData dataWithContentsOfFile:profilePath];
    return WarfireProvisioningProfileDataAllowsDebugging(profileData);
}

NS_ASSUME_NONNULL_END

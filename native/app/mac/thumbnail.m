#import "native.h"
#import <Accelerate/Accelerate.h>
#import <ImageIO/ImageIO.h>

uint64_t sc_thumbnail(const uint8_t *bytes, size_t length, uint32_t side, uint8_t *rgba, size_t room) {
    @autoreleasepool {
        NSURL *file = [NSURL fileURLWithPath:sc_string(bytes, length)];
        CGImageSourceRef source = CGImageSourceCreateWithURL((__bridge CFURLRef)file, NULL);
        if (!source) return 0;
        NSDictionary *how = @{
            (id)kCGImageSourceCreateThumbnailFromImageAlways : @YES,
            (id)kCGImageSourceCreateThumbnailWithTransform : @YES,
            (id)kCGImageSourceThumbnailMaxPixelSize : @(side),
            (id)kCGImageSourceShouldCache : @NO,
        };
        CGImageRef image = CGImageSourceCreateThumbnailAtIndex(source, 0, (__bridge CFDictionaryRef)how);
        CFRelease(source);
        if (!image) return 0;
        size_t width = CGImageGetWidth(image), height = CGImageGetHeight(image);
        CGColorSpaceRef srgb = CGColorSpaceCreateWithName(kCGColorSpaceSRGB);
        vImage_CGImageFormat format = { .bitsPerComponent = 8, .bitsPerPixel = 32, .colorSpace = srgb, .bitmapInfo = (CGBitmapInfo)kCGImageAlphaLast };
        vImage_Buffer into = { .data = rgba, .width = width, .height = height, .rowBytes = width * 4 };
        BOOL fits = width * height * 4 <= room;
        BOOL drawn = fits && vImageBuffer_InitWithCGImage(&into, &format, NULL, image, kvImageNoAllocate) == kvImageNoError;
        CGColorSpaceRelease(srgb);
        CGImageRelease(image);
        return drawn ? (uint64_t)width << 32 | height : 0;
    }
}

// swift-tools-version: 6.0
import PackageDescription

let package = Package(
    name: "OpenDictation",
    platforms: [.macOS(.v14)],
    dependencies: [
        .package(url: "https://github.com/FluidInference/FluidAudio.git", exact: "0.18.5"),
    ],
    targets: [
        .target(name: "DictationCore"),
        .executableTarget(
            name: "OpenDictation",
            dependencies: ["DictationCore", .product(name: "FluidAudio", package: "FluidAudio")]
        ),
        .testTarget(name: "DictationCoreTests", dependencies: ["DictationCore"]),
    ],
    swiftLanguageModes: [.v5]
)

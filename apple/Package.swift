// swift-tools-version: 5.9
import PackageDescription

let package = Package(
    name: "UsageMonitorKit",
    platforms: [.iOS(.v17), .macOS(.v14)],
    products: [.library(name: "UsageMonitorKit", targets: ["UsageMonitorKit"])],
    targets: [
        .target(name: "UsageMonitorKit"),
        .testTarget(name: "UsageMonitorKitTests", dependencies: ["UsageMonitorKit"])
    ]
)

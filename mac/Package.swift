// swift-tools-version:6.0
import PackageDescription

let package = Package(
    name: "FundTrail",
    platforms: [.macOS(.v14)],
    targets: [
        .target(name: "FundTrailKit"),
        .executableTarget(name: "FundTrail", dependencies: ["FundTrailKit"]),
        .testTarget(name: "FundTrailKitTests", dependencies: ["FundTrailKit"]),
    ]
)

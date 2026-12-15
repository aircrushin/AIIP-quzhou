import AppKit

@main
struct QuYouliDesktopMain {
    @MainActor
    static func main() {
        let options = LaunchOptions.parse()
        let app = NSApplication.shared
        app.setActivationPolicy(options.smokeTest ? .accessory : .regular)
        let delegate = AppDelegate(options: options)
        app.delegate = delegate
        withExtendedLifetime(delegate) {
            app.run()
        }
    }
}

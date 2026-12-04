import SwiftUI

struct RootView: View {
    private enum Tab: Hashable { case feeCheck, usage, home, bills, compare, settings }

    @EnvironmentObject private var model: AppModel
    @State private var tab = Tab.feeCheck

    private var isLinked: Bool {
        if case .linked = model.linkState { return true }
        return false
    }

    var body: some View {
        TabView(selection: $tab) {
            // The front door: works with no account and no data.
            FeeCheckView()
                .tabItem { Label("Fee Check", systemImage: "checkmark.seal") }
                .tag(Tab.feeCheck)

            if isLinked {
                NavigationStack { DashboardView() }
                    .tabItem { Label("Home", systemImage: "house") }
                    .tag(Tab.home)
                NavigationStack { BillsListView() }
                    .tabItem { Label("Bills", systemImage: "doc.text") }
                    .tag(Tab.bills)
                NavigationStack { CompareView() }
                    .tabItem { Label("Compare", systemImage: "person.2") }
                    .tag(Tab.compare)
                NavigationStack { SettingsView() }
                    .tabItem { Label("Settings", systemImage: "gearshape") }
                    .tag(Tab.settings)
            } else {
                ConnectAccountView()
                    .tabItem { Label("My usage", systemImage: "bolt") }
                    .tag(Tab.usage)
            }
        }
        .tint(KW.accent)
        .onChange(of: isLinked) { _, linked in
            // Keep the user in the usage area when its tabs appear or disappear.
            if linked, tab == .usage { tab = .home }
            if !linked, tab != .feeCheck { tab = .usage }
        }
    }
}

#Preview {
    RootView().environmentObject(AppModel(restoreImport: false))
}

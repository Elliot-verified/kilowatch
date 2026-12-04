import SwiftUI
import UIKit

/// "Is your energy fee fair?" The app's front door, mirroring the web page:
/// inputs, the answer, and a letter to the landlord when the fee runs high.
/// Works with no utility account and sends nothing anywhere.
struct FeeCheckView: View {
    private enum Field: Hashable { case fee, sqft, name, address, landlord, letter }

    @State private var feeText = "155"
    @State private var covers = FeeCheck.Covers()
    @State private var heatFuel = FeeCheck.Fuel.gas
    @State private var waterFuel = FeeCheck.Fuel.gas
    @State private var borough = FeeCheck.Borough.manhattan
    @State private var building = FeeCheck.Building.apt5
    @State private var bedrooms = 1
    @State private var people = 2
    @State private var ac = true
    @State private var sqftText = ""
    @State private var showSqft = false

    @State private var showLetter = false
    @State private var name = ""
    @State private var address = ""
    @State private var landlord = ""
    @State private var letterText = ""
    @State private var letterDirty = false
    @State private var copied = false

    @FocusState private var focus: Field?

    // MARK: Derived

    private var input: FeeCheck.Input? {
        guard covers.any, let fee = Double(feeText.replacingOccurrences(of: ",", with: "")), fee > 0, fee <= 2000 else { return nil }
        let sq = Double(sqftText) ?? 0
        let given = sq >= 150 && sq <= 5000
        return FeeCheck.Input(fee: fee, covers: covers, heatFuel: heatFuel, waterFuel: waterFuel,
                              borough: borough, building: building, bedrooms: bedrooms,
                              sqft: given ? sq : FeeCheck.typicalSqft(bedrooms: bedrooms), sqftGiven: given,
                              people: people, ac: ac)
    }

    private struct LetterKey: Equatable {
        var input: FeeCheck.Input?
        var name, address, landlord: String
    }

    private var letterKey: LetterKey { LetterKey(input: input, name: name, address: address, landlord: landlord) }

    private func freshLetter() -> String? {
        guard let input else { return nil }
        return FeeCheckText.letter(input, FeeCheck.check(input), name: name, address: address, landlord: landlord)
    }

    // MARK: Body

    var body: some View {
        NavigationStack {
            ScrollViewReader { proxy in
                ScrollView {
                    VStack(alignment: .leading, spacing: 22) {
                        header
                        hero
                        form(proxy)
                        ResultCard(input: input, emptyMessage: covers.any ? "Enter your monthly fee to compare it." : "Pick at least one thing your fee covers.") {
                            focus = nil
                            letterDirty = false
                            letterText = freshLetter() ?? ""
                            showLetter = true
                            DispatchQueue.main.asyncAfter(deadline: .now() + 0.1) {
                                withAnimation { proxy.scrollTo("letter", anchor: .top) }
                            }
                        }
                        .id("result")
                        if showLetter { letterCard.id("letter") }
                        howWeKnow
                        sources
                    }
                    .padding(.horizontal, 16)
                    .padding(.bottom, 32)
                }
                .scrollDismissesKeyboard(.interactively)
                // With the navigation bar hidden, cover the status bar area so scrolled
                // content doesn't run under the clock.
                .overlay(alignment: .top) {
                    KW.bg.ignoresSafeArea(edges: .top).frame(height: 0)
                }
            }
            .background(KW.bg.ignoresSafeArea())
            .toolbar(.hidden, for: .navigationBar)
            .toolbar {
                ToolbarItemGroup(placement: .keyboard) {
                    Spacer()
                    Button("Done") { focus = nil }
                }
            }
            .onChange(of: letterKey) { _, _ in
                if showLetter, !letterDirty, let text = freshLetter() { letterText = text }
            }
        }
    }

    // MARK: Header and hero

    private var header: some View {
        HStack(spacing: 10) {
            BrandMark()
            Text("Kilowatch")
                .font(.system(size: 19, weight: .bold))
                .tracking(-0.2)
                .foregroundStyle(KW.ink)
            Spacer(minLength: 8)
            HStack(spacing: 6) {
                Circle().fill(KW.good).frame(width: 6, height: 6)
                Text("No utility account needed")
                    .font(.system(size: 12.5, weight: .semibold))
                    .foregroundStyle(KW.good)
                    .lineLimit(1)
                    .minimumScaleFactor(0.8)
            }
            .padding(.horizontal, 10)
            .padding(.vertical, 5)
            .background(KW.goodSoft, in: Capsule())
        }
        .padding(.top, 14)
    }

    private var hero: some View {
        VStack(alignment: .leading, spacing: 12) {
            Text("Is your energy fee fair?")
                .font(.system(size: 34, weight: .bold))
                .tracking(-1)
                .foregroundStyle(KW.ink)
                .accessibilityAddTraits(.isHeader)
            Text("Compare the flat energy fee you pay your landlord with what similar New York homes pay, using public data. If it's high, we draft the letter.")
                .font(.system(size: 17))
                .foregroundStyle(KW.ink2)
        }
        .padding(.top, 4)
    }

    // MARK: Form

    private func form(_ proxy: ScrollViewProxy) -> some View {
        VStack(alignment: .leading, spacing: 20) {
            fieldset(1, "Your fee") {
                label("Flat energy fee you pay each month")
                HStack(spacing: 6) {
                    Text("$").font(.system(size: 22, weight: .semibold)).foregroundStyle(KW.muted)
                    TextField("0", text: $feeText)
                        .keyboardType(.decimalPad)
                        .font(.system(size: 26, weight: .bold))
                        .monospacedDigit()
                        .foregroundStyle(KW.ink)
                        .focused($focus, equals: .fee)
                        .accessibilityLabel("Flat energy fee, dollars per month")
                    Text("/ month").font(.system(size: 13)).foregroundStyle(KW.muted)
                }
                .padding(.horizontal, 14)
                .padding(.vertical, 12)
                .kwField()
                Text("Example inputs. Change them to match your home.")
                    .font(.system(size: 12, weight: .semibold))
                    .foregroundStyle(KW.muted)
            }

            fieldset(2, "What the fee covers") {
                Grid(horizontalSpacing: 8, verticalSpacing: 8) {
                    GridRow {
                        CoverTile(title: "Electricity", subtitle: "Lights, appliances, AC", isOn: $covers.electricity)
                        CoverTile(title: "Cooking gas", subtitle: "Gas stove", isOn: $covers.cookingGas)
                    }
                    GridRow {
                        CoverTile(title: "Heat", subtitle: "Space heating", isOn: $covers.heat,
                                  fuel: $heatFuel, fuelNames: [.gas: "Gas heat", .electric: "Electric heat"])
                        CoverTile(title: "Hot water", subtitle: "Water heater", isOn: $covers.hotWater,
                                  fuel: $waterFuel, fuelNames: [.gas: "Gas heater", .electric: "Electric heater"])
                    }
                }
            }

            fieldset(3, "Your home") {
                HStack(alignment: .top, spacing: 10) {
                    VStack(alignment: .leading, spacing: 6) {
                        label("Borough")
                        MenuField(title: borough.title) {
                            Picker("Borough", selection: $borough) {
                                ForEach(FeeCheck.Borough.allCases) { Text($0.title).tag($0) }
                            }
                        }
                    }
                    VStack(alignment: .leading, spacing: 6) {
                        label("Building")
                        MenuField(title: building.title) {
                            Picker("Building", selection: $building) {
                                ForEach(FeeCheck.Building.allCases) { Text($0.title).tag($0) }
                            }
                        }
                    }
                }

                VStack(alignment: .leading, spacing: 6) {
                    label("Bedrooms")
                    HStack(spacing: 3) {
                        ForEach(0..<4, id: \.self) { value in
                            Button {
                                bedrooms = value
                            } label: {
                                Text(value == 0 ? "Studio" : (value == 3 ? "3+" : "\(value)"))
                                    .font(.system(size: 13.5, weight: .semibold))
                                    .foregroundStyle(bedrooms == value ? KW.ink : KW.ink2)
                                    .frame(maxWidth: .infinity)
                                    .padding(.vertical, 8)
                                    .background {
                                        if bedrooms == value {
                                            RoundedRectangle(cornerRadius: 9, style: .continuous)
                                                .fill(KW.surface)
                                                .shadow(color: .black.opacity(0.12), radius: 1, y: 1)
                                        }
                                    }
                                    .contentShape(Rectangle())
                            }
                            .buttonStyle(.plain)
                            .accessibilityLabel(value == 0 ? "Studio" : (value == 3 ? "3 or more bedrooms" : "\(value) bedroom\(value == 1 ? "" : "s")"))
                            .accessibilityAddTraits(bedrooms == value ? .isSelected : [])
                        }
                    }
                    .padding(3)
                    .background(KW.soft, in: RoundedRectangle(cornerRadius: 12, style: .continuous))
                }

                HStack(alignment: .top, spacing: 10) {
                    VStack(alignment: .leading, spacing: 6) {
                        label("People at home")
                        HStack(spacing: 0) {
                            stepButton("minus", "One fewer person") { people = max(1, people - 1) }
                            Text(people >= 6 ? "6+" : "\(people)")
                                .font(.system(size: 15, weight: .bold))
                                .monospacedDigit()
                                .foregroundStyle(KW.ink)
                                .frame(maxWidth: .infinity)
                            stepButton("plus", "One more person") { people = min(6, people + 1) }
                        }
                        .clipShape(RoundedRectangle(cornerRadius: 12, style: .continuous))
                        .overlay(RoundedRectangle(cornerRadius: 12, style: .continuous).stroke(KW.line, lineWidth: 1))
                        .accessibilityElement(children: .contain)
                    }
                    VStack(alignment: .leading, spacing: 6) {
                        label("Air conditioning")
                        Toggle(isOn: $ac) {
                            Text("Yes, I use AC").font(.system(size: 13.5, weight: .semibold)).foregroundStyle(KW.ink2)
                        }
                        .tint(KW.accent)
                        .frame(height: 40)
                    }
                }

                DisclosureGroup(isExpanded: $showSqft) {
                    VStack(alignment: .leading, spacing: 6) {
                        label("Size (sq ft)")
                        TextField("e.g. 700", text: $sqftText)
                            .keyboardType(.numberPad)
                            .font(.system(size: 15))
                            .focused($focus, equals: .sqft)
                            .padding(.horizontal, 12)
                            .padding(.vertical, 10)
                            .kwField()
                        Text("Leave blank and we use the typical size for your bedroom count.")
                            .font(.system(size: 12.5))
                            .foregroundStyle(KW.muted)
                    }
                    .padding(.top, 10)
                } label: {
                    Text("Know your floor area?").font(.system(size: 13, weight: .semibold)).foregroundStyle(KW.ink2)
                }
                .tint(KW.muted)
            }

            Button {
                focus = nil
                withAnimation { proxy.scrollTo("result", anchor: .top) }
            } label: {
                Text("Check my fee")
                    .font(.system(size: 15, weight: .bold))
                    .foregroundStyle(.white)
                    .frame(maxWidth: .infinity)
                    .padding(.vertical, 13)
                    .background(KW.accent, in: RoundedRectangle(cornerRadius: 12, style: .continuous))
            }
            .buttonStyle(.plain)
        }
        .kwCard(padding: 18)
    }

    private func fieldset<Content: View>(_ number: Int, _ title: String, @ViewBuilder content: () -> Content) -> some View {
        VStack(alignment: .leading, spacing: 12) {
            HStack(spacing: 8) {
                Text("\(number)")
                    .font(.system(size: 11, weight: .bold))
                    .foregroundStyle(KW.ink2)
                    .frame(width: 20, height: 20)
                    .background(KW.soft, in: RoundedRectangle(cornerRadius: 6, style: .continuous))
                Text(title.uppercased())
                    .font(.system(size: 12, weight: .bold))
                    .tracking(1.2)
                    .foregroundStyle(KW.muted)
            }
            .accessibilityElement(children: .combine)
            .accessibilityAddTraits(.isHeader)
            content()
        }
    }

    private func label(_ text: String) -> some View {
        Text(text).font(.system(size: 13.5, weight: .semibold)).foregroundStyle(KW.ink2)
    }

    private func stepButton(_ symbol: String, _ a11y: String, action: @escaping () -> Void) -> some View {
        Button(action: action) {
            Image(systemName: symbol)
                .font(.system(size: 14, weight: .semibold))
                .foregroundStyle(KW.ink)
                .frame(width: 40, height: 40)
                .background(KW.soft)
        }
        .buttonStyle(.plain)
        .accessibilityLabel(a11y)
    }

    // MARK: Letter

    private var letterCard: some View {
        VStack(alignment: .leading, spacing: 12) {
            VStack(alignment: .leading, spacing: 6) {
                Text("Your letter").font(.system(size: 22, weight: .bold)).tracking(-0.4).foregroundStyle(KW.ink)
                Text("Fill in what you'd like. Edit anything in the letter before you send it.")
                    .font(.system(size: 12.5)).foregroundStyle(KW.muted)
            }
            letterField("Your name", "Your name", $name, .name, content: .name)
            letterField("Apartment and address", "Apt 4B, 210 W 107th St", $address, .address, content: .fullStreetAddress)
            letterField("Landlord or manager", "Building management", $landlord, .landlord, content: nil)

            HStack(spacing: 10) {
                Button {
                    UIPasteboard.general.string = letterText
                    copied = true
                    DispatchQueue.main.asyncAfter(deadline: .now() + 1.8) { copied = false }
                } label: {
                    Text("Copy letter")
                        .font(.system(size: 15, weight: .bold))
                        .foregroundStyle(.white)
                        .padding(.horizontal, 18)
                        .padding(.vertical, 13)
                        .background(KW.accent, in: RoundedRectangle(cornerRadius: 12, style: .continuous))
                }
                .buttonStyle(.plain)
                if copied {
                    Text("Copied").font(.system(size: 13, weight: .bold)).foregroundStyle(KW.good)
                }
            }

            VStack(alignment: .leading, spacing: 10) {
                Text("What happens next").font(.system(size: 12.5, weight: .bold)).foregroundStyle(KW.ink2)
                nextStep(1, "You send the letter, by email or on paper. Keep a copy.", pilot: false)
                nextStep(2, "We follow your next two fee notices to see if the fee changes.", pilot: true)
                nextStep(3, "You pay only if your fee drops: 35% of the first year's savings.", pilot: true)
            }
            .padding(.top, 4)

            VStack(alignment: .leading, spacing: 6) {
                label("Letter")
                TextEditor(text: Binding(
                    get: { letterText },
                    set: { new in
                        if new != letterText { letterText = new; letterDirty = true }
                    }))
                    .font(.system(size: 14.5))
                    .lineSpacing(4)
                    .foregroundStyle(KW.ink)
                    .scrollContentBackground(.hidden)
                    .focused($focus, equals: .letter)
                    .frame(minHeight: 420)
                    .padding(.horizontal, 12)
                    .padding(.vertical, 8)
                    .background(KW.surface, in: RoundedRectangle(cornerRadius: 14, style: .continuous))
                    .overlay(RoundedRectangle(cornerRadius: 14, style: .continuous).stroke(KW.line, lineWidth: 1))
            }
            .padding(.top, 6)
        }
        .kwCard()
    }

    private func letterField(_ title: String, _ placeholder: String, _ text: Binding<String>, _ field: Field,
                             content: UITextContentType?) -> some View {
        VStack(alignment: .leading, spacing: 6) {
            label(title)
            TextField(placeholder, text: text)
                .textContentType(content)
                .font(.system(size: 15))
                .focused($focus, equals: field)
                .padding(.horizontal, 12)
                .padding(.vertical, 10)
                .kwField()
        }
    }

    private func nextStep(_ number: Int, _ text: String, pilot: Bool) -> some View {
        HStack(alignment: .top, spacing: 10) {
            Text("\(number)")
                .font(.system(size: 12, weight: .bold))
                .foregroundStyle(KW.ink)
                .frame(width: 26, height: 26)
                .background(KW.soft, in: RoundedRectangle(cornerRadius: 8, style: .continuous))
            VStack(alignment: .leading, spacing: 2) {
                Text(text).font(.system(size: 13.5)).foregroundStyle(KW.ink2)
                if pilot {
                    Text("PILOT · BY HAND").font(.system(size: 11.5, weight: .bold)).tracking(0.5).foregroundStyle(KW.muted)
                }
            }
        }
    }

    // MARK: How we know

    private var howWeKnow: some View {
        VStack(spacing: 16) {
            howCard("18,496", "Built on public data",
                    "Usage for each kind of home comes from the U.S. Energy Information Administration's 2020 survey of 18,496 homes, adjusted for New York's climate and priced at Con Edison and National Grid 2025 rates.")
            howCard("182", "Checked against real apartments",
                    "We tested the estimate against 182 New York apartment renters who pay their own utility bills. It came out slightly above what they really use, so a flagged fee is not the result of a lowballed comparison. The range we show is where the middle half of those homes landed.")
            howCard("12", "Every figure has a source",
                    "Each usage figure and rate traces to one of 12 public sources, including the EIA, Con Edison, National Grid, the New York State Department of Public Service and the National Weather Service.")
        }
    }

    private func howCard(_ big: String, _ title: String, _ body: String) -> some View {
        VStack(alignment: .leading, spacing: 6) {
            Text(big).font(.system(size: 34, weight: .bold)).tracking(-0.7).monospacedDigit().foregroundStyle(KW.accent)
            Text(title).font(.system(size: 22, weight: .bold)).tracking(-0.4).foregroundStyle(KW.ink)
            Text(body).font(.system(size: 14)).foregroundStyle(KW.ink2)
        }
        .kwCard()
        .accessibilityElement(children: .combine)
    }

    private var sources: some View {
        VStack(alignment: .leading, spacing: 14) {
            Text("Sources: [EIA Residential Energy Consumption Survey 2020](https://www.eia.gov/consumption/residential/data/2020/) · [Con Edison average monthly electric bills](https://www.coned.com/-/media/files/coned/documents/rates/electric/average-monthly-electric-bills.pdf) · [NWS Central Park degree days](https://www.weather.gov/media/okx/Climate/CentralPark/heatingdegdays.pdf) · [NYS PSC, National Grid NYC rates](https://dps.ny.gov/news/psc-dramatically-reduces-gas-utilities-rate-request). Engine: Team 107's nyc-bill-check model.")
                .tint(KW.muted)
            Text("Kilowatch · Team 107 · Cornell Tech Product Studio")
            Text("Estimates, not a utility bill. We never contact your landlord for you without your OK.")
        }
        .font(.system(size: 12.5))
        .foregroundStyle(KW.muted)
    }
}

// MARK: - Form pieces

/// A selectable tile for one service the fee covers, with an optional fuel choice.
private struct CoverTile: View {
    let title: String
    let subtitle: String
    @Binding var isOn: Bool
    var fuel: Binding<FeeCheck.Fuel>? = nil
    var fuelNames: [FeeCheck.Fuel: String] = [:]

    var body: some View {
        VStack(alignment: .leading, spacing: 6) {
            Button {
                isOn.toggle()
            } label: {
                HStack(alignment: .top, spacing: 10) {
                    Image(systemName: isOn ? "checkmark.square.fill" : "square")
                        .font(.system(size: 17))
                        .foregroundStyle(isOn ? KW.accent : KW.muted)
                    VStack(alignment: .leading, spacing: 2) {
                        Text(title).font(.system(size: 14, weight: .bold)).foregroundStyle(KW.ink)
                        Text(subtitle).font(.system(size: 12)).foregroundStyle(KW.muted)
                            .fixedSize(horizontal: false, vertical: true)
                    }
                    Spacer(minLength: 0)
                }
                .contentShape(Rectangle())
            }
            .buttonStyle(.plain)
            .accessibilityLabel("\(title), \(subtitle)")
            .accessibilityAddTraits(isOn ? .isSelected : [])

            if isOn, let fuel {
                Menu {
                    Picker("Fuel", selection: fuel) {
                        ForEach(FeeCheck.Fuel.allCases) { Text(fuelNames[$0] ?? $0.rawValue.capitalized).tag($0) }
                    }
                } label: {
                    HStack(spacing: 4) {
                        Text(fuelNames[fuel.wrappedValue] ?? "")
                        Spacer(minLength: 0)
                        Image(systemName: "chevron.up.chevron.down").font(.system(size: 9, weight: .semibold))
                    }
                    .font(.system(size: 12.5))
                    .foregroundStyle(KW.ink)
                    .padding(.horizontal, 8)
                    .padding(.vertical, 5)
                    .background(KW.surface, in: RoundedRectangle(cornerRadius: 8, style: .continuous))
                    .overlay(RoundedRectangle(cornerRadius: 8, style: .continuous).stroke(KW.line, lineWidth: 1))
                }
                .padding(.leading, 27)
            }
        }
        .padding(.horizontal, 12)
        .padding(.vertical, 10)
        .frame(maxWidth: .infinity, maxHeight: .infinity, alignment: .topLeading)
        .background(isOn ? KW.accentSoft : KW.surface, in: RoundedRectangle(cornerRadius: 12, style: .continuous))
        .overlay(RoundedRectangle(cornerRadius: 12, style: .continuous).stroke(isOn ? KW.accent : KW.line, lineWidth: 1))
    }
}

/// A bordered field that opens a menu of choices.
private struct MenuField<Content: View>: View {
    let title: String
    @ViewBuilder var content: () -> Content

    var body: some View {
        Menu(content: content) {
            HStack(spacing: 6) {
                Text(title).font(.system(size: 15)).foregroundStyle(KW.ink).lineLimit(1).minimumScaleFactor(0.8)
                Spacer(minLength: 0)
                Image(systemName: "chevron.up.chevron.down").font(.system(size: 11, weight: .semibold)).foregroundStyle(KW.muted)
            }
            .padding(.horizontal, 12)
            .padding(.vertical, 10)
            .kwField()
        }
    }
}

// MARK: - Result

private struct ResultCard: View {
    let input: FeeCheck.Input?
    let emptyMessage: String
    let onDraft: () -> Void

    var body: some View {
        VStack(alignment: .leading, spacing: 20) {
            if let input {
                filled(input, FeeCheck.check(input))
            } else {
                Text(emptyMessage)
                    .font(.system(size: 24, weight: .bold))
                    .tracking(-0.5)
                    .foregroundStyle(KW.muted)
            }
            Text("A gap is a reason to ask, not proof of an overcharge. Usage varies from home to home, so we show a range and ask your landlord to explain the fee.")
                .font(.system(size: 12.5))
                .foregroundStyle(KW.muted)
        }
        .kwCard()
    }

    @ViewBuilder
    private func filled(_ i: FeeCheck.Input, _ r: FeeCheck.Result) -> some View {
        let tone = toneColors(r.verdict)
        let d = FeeCheckText.m0(r.diff)

        Text(r.verdict.title.uppercased())
            .font(.system(size: 12.5, weight: .heavy))
            .tracking(0.75)
            .foregroundStyle(tone.fg)
            .padding(.horizontal, 11)
            .padding(.vertical, 6)
            .background(tone.bg, in: Capsule())

        VStack(alignment: .leading, spacing: 6) {
            Text(headline(r, d))
                .font(.system(size: 26, weight: .bold))
                .tracking(-0.5)
                .foregroundStyle(KW.ink)
                .fixedSize(horizontal: false, vertical: true)
                .accessibilityAddTraits(.isHeader)
            Text(annual(r, d))
                .font(.system(size: 16))
                .foregroundStyle(KW.ink2)
                .fixedSize(horizontal: false, vertical: true)
        }

        HStack(spacing: 10) {
            num("Your fee", FeeCheckText.m0(i.fee), "per month")
            num("Typical home", FeeCheckText.m0(r.typical), "per month")
            num("Most homes", r.hasRange ? "\(FeeCheckText.m0(r.lo))–\(FeeCheckText.m0(r.hi))" : FeeCheckText.m0(r.typical),
                r.hasRange ? "middle half" : "gas only, no range yet")
        }

        FeeScale(fee: i.fee, typical: r.typical, lo: r.lo, hi: r.hi, hasRange: r.hasRange, dot: tone.fg)
            .accessibilityHidden(true)

        Text("Similar home: \(FeeCheckText.homeText(i))")
            .font(.system(size: 13.5))
            .foregroundStyle(KW.ink2)
            .padding(.horizontal, 12)
            .padding(.vertical, 10)
            .frame(maxWidth: .infinity, alignment: .leading)
            .background(KW.soft, in: RoundedRectangle(cornerRadius: 12, style: .continuous))

        breakdown(r)

        VStack(alignment: .leading, spacing: 10) {
            Button(action: onDraft) {
                HStack(spacing: 8) {
                    Image(systemName: "envelope").font(.system(size: 14, weight: .semibold))
                    Text("Draft a letter to my landlord").font(.system(size: 15, weight: .bold))
                }
                .foregroundStyle(KW.bg)
                .padding(.horizontal, 18)
                .padding(.vertical, 13)
                .background(KW.ink, in: RoundedRectangle(cornerRadius: 12, style: .continuous))
                .opacity(r.verdict.isHigh ? 1 : 0.45)
            }
            .buttonStyle(.plain)
            .disabled(!r.verdict.isHigh)
            Text(r.verdict.isHigh ? "Free. You decide whether to send it." : "Your fee looks fair. No letter needed.")
                .font(.system(size: 12.5))
                .foregroundStyle(KW.muted)
        }
    }

    private func toneColors(_ verdict: FeeCheck.Verdict) -> (fg: Color, bg: Color) {
        switch verdict {
        case .wellAbove: return (KW.bad, KW.badSoft)
        case .above: return (KW.warn, KW.warnSoft)
        case .typical, .below: return (KW.good, KW.goodSoft)
        }
    }

    private func headline(_ r: FeeCheck.Result, _ d: String) -> String {
        switch r.verdict {
        case .wellAbove, .above: return "Your fee is \(d)\u{00A0}a\u{00A0}month above a typical similar home."
        case .typical: return "Your fee is about the same as a typical similar home."
        case .below: return "Your fee is \(d)\u{00A0}a\u{00A0}month below a typical similar home."
        }
    }

    private func annual(_ r: FeeCheck.Result, _ d: String) -> String {
        switch r.verdict {
        case .wellAbove, .above:
            return "That's about \(FeeCheckText.m0(r.annualGap)) a year, or \(Int((r.pct * 100).rounded()))% more than a typical home pays for the same services."
        case .typical:
            return "Within 10% of what a similar home pays (\(r.diff >= 0 ? "\(d) more" : "\(d) less") a month)."
        case .below:
            return "A similar home would pay more for the same services. Nothing to fix here."
        }
    }

    private func num(_ title: String, _ value: String, _ caption: String) -> some View {
        VStack(alignment: .leading, spacing: 2) {
            Text(title.uppercased())
                .font(.system(size: 10.5, weight: .bold))
                .tracking(0.8)
                .foregroundStyle(KW.muted)
                .lineLimit(1)
                .minimumScaleFactor(0.7)
            Text(value)
                .font(.system(size: 21, weight: .bold))
                .tracking(-0.4)
                .monospacedDigit()
                .foregroundStyle(KW.ink)
                .lineLimit(1)
                .minimumScaleFactor(0.55)
            Text(caption)
                .font(.system(size: 12.5))
                .foregroundStyle(KW.muted)
                .lineLimit(1)
                .minimumScaleFactor(0.7)
        }
        .padding(.horizontal, 11)
        .padding(.vertical, 10)
        .frame(maxWidth: .infinity, alignment: .leading)
        .background(KW.soft, in: RoundedRectangle(cornerRadius: 14, style: .continuous))
        .accessibilityElement(children: .combine)
    }

    private struct Row: Identifiable {
        let id = UUID()
        let label: String
        let quantity: String
        let cost: String
    }

    private func breakdown(_ r: FeeCheck.Result) -> some View {
        var rows: [Row] = r.eParts.map {
            Row(label: FeeCheckText.electricLabel($0.use), quantity: "\(Int($0.monthly.rounded())) kWh",
                cost: FeeCheckText.money(r.electric.rate * $0.monthly))
        }
        if r.eFixed > 0 { rows.append(Row(label: "\(r.electric.name) monthly customer charge", quantity: "", cost: FeeCheckText.money(r.eFixed))) }
        rows += r.gParts.map {
            Row(label: FeeCheckText.gasLabel($0.use), quantity: String(format: "%.1f therms", $0.monthly),
                cost: FeeCheckText.money(r.gas.rate * $0.monthly))
        }
        if r.gFixed > 0 { rows.append(Row(label: "\(r.gas.name) gas customer charge", quantity: "", cost: FeeCheckText.money(r.gFixed))) }

        return VStack(spacing: 0) {
            ForEach(rows) { row in
                HStack(alignment: .firstTextBaseline, spacing: 12) {
                    Text(row.label).foregroundStyle(KW.ink).fixedSize(horizontal: false, vertical: true)
                    Spacer(minLength: 0)
                    Text(row.quantity).foregroundStyle(KW.ink2).lineLimit(1)
                    Text(row.cost).foregroundStyle(KW.ink2).lineLimit(1).frame(minWidth: 52, alignment: .trailing)
                }
                .padding(.vertical, 8)
                .accessibilityElement(children: .combine)
                Rectangle().fill(KW.line).frame(height: 1)
            }
            HStack(alignment: .firstTextBaseline, spacing: 12) {
                Text("Typical monthly cost, same services").fixedSize(horizontal: false, vertical: true)
                Spacer(minLength: 0)
                Text(FeeCheckText.money(r.typical)).lineLimit(1)
            }
            .fontWeight(.heavy)
            .foregroundStyle(KW.ink)
            .padding(.vertical, 8)
            .accessibilityElement(children: .combine)
        }
        .font(.system(size: 14))
        .monospacedDigit()
    }
}

/// Where the fee sits against the typical cost and the middle-half range.
private struct FeeScale: View {
    let fee, typical, lo, hi: Double
    let hasRange: Bool
    let dot: Color

    var body: some View {
        GeometryReader { geo in
            let width = geo.size.width
            let top = max(fee, hi) * 1.15
            let x: (Double) -> CGFloat = { CGFloat(min(1, max(0, $0 / top))) * width }
            let close = abs(fee - typical) / top < 0.16

            ZStack(alignment: .topLeading) {
                Capsule().fill(KW.soft).frame(width: width, height: 10).offset(y: 30)
                Capsule().fill(KW.band)
                    .frame(width: max(width * 0.006, CGFloat((hi - lo) / top) * width), height: 10)
                    .offset(x: x(lo), y: 30)
                RoundedRectangle(cornerRadius: 1).fill(KW.accent).frame(width: 2, height: 26).offset(x: x(typical) - 1, y: 22)
                Circle().fill(dot).frame(width: 14, height: 14)
                    .padding(4)
                    .background(Circle().fill(KW.surface))
                    .shadow(color: .black.opacity(0.25), radius: 2, y: 1)
                    .offset(x: x(fee) - 11, y: 24)

                tag("Typical \(FeeCheckText.m0(typical))", at: x(typical), y: 8, width: width, strong: false)
                tag("You \(FeeCheckText.m0(fee))", at: x(fee), y: close ? 60 : 8, width: width, strong: true)
                if hasRange && !close {
                    tag(FeeCheckText.m0(lo), at: x(lo), y: 60, width: width, strong: false)
                    tag(FeeCheckText.m0(hi), at: x(hi), y: 60, width: width, strong: false)
                }
            }
        }
        .frame(height: 74)
    }

    private func tag(_ text: String, at x: CGFloat, y: CGFloat, width: CGFloat, strong: Bool) -> some View {
        Text(text)
            .font(.system(size: 12, weight: strong ? .heavy : .semibold))
            .foregroundStyle(strong ? KW.ink : KW.muted)
            .fixedSize()
            .position(x: min(max(x, 40), width - 40), y: y)
    }
}

#Preview {
    FeeCheckView()
}

import Foundation

/// The fee-check model: what a similar New York home would pay for the
/// services a flat energy fee covers.
///
/// This is a line-for-line port of the model in the web page (web/index.html),
/// which copies its parameters from Team 107's nyc-bill-check baselines
/// (EIA RECS 2020 usage, adjusted for New York's climate, priced at 2025
/// Con Edison and National Grid rates). Keep the two in sync; the unit tests
/// pin this port to values produced by the page's own JavaScript.
enum FeeCheck {
    enum Building: String, CaseIterable, Identifiable {
        case apt5, apt24, sfa
        var id: String { rawValue }

        var title: String {
            switch self {
            case .apt5: return "5+ unit building"
            case .apt24: return "2–4 unit building"
            case .sfa: return "Townhouse"
            }
        }

        var params: Params {
            switch self {
            case .apt5:
                return Params(label: "apartment in a building with 5+ units", sqft: 870, people: 1.82,
                              eHeat: 1248, eWater: 1521, eCool: 855, eFridge: 501, eOther: 2077,
                              gHeat: 157.624, gWater: 146.217, gOther: 31.11)
            case .apt24:
                return Params(label: "apartment in a 2–4 unit building", sqft: 1040, people: 2.5,
                              eHeat: 1740, eWater: 1840, eCool: 1135, eFridge: 563, eOther: 2807,
                              gHeat: 400.282, gWater: 207.4, gOther: 64.294)
            case .sfa:
                return Params(label: "townhouse", sqft: 1802, people: 2.69,
                              eHeat: 2688, eWater: 2652, eCool: 1523, eFridge: 772, eOther: 4058,
                              gHeat: 484.279, gWater: 208.437, gOther: 31.11)
            }
        }
    }

    /// Typical home of one building type: annual kWh (e) and therms (g) by end use.
    struct Params {
        let label: String
        let sqft: Double
        let people: Double
        let eHeat, eWater, eCool, eFridge, eOther: Double
        let gHeat, gWater, gOther: Double
    }

    enum Borough: String, CaseIterable, Identifiable {
        case manhattan, bronx, brooklyn, queens, staten
        var id: String { rawValue }

        var title: String {
            switch self {
            case .manhattan: return "Manhattan"
            case .bronx: return "Bronx"
            case .brooklyn: return "Brooklyn"
            case .queens: return "Queens"
            case .staten: return "Staten Island"
            }
        }

        /// As it reads mid-sentence: "in the Bronx".
        var inSentence: String { self == .bronx ? "the Bronx" : title }

        /// Con Edison delivers gas in Manhattan and the Bronx; National Grid elsewhere.
        var gasUtility: Utility {
            switch self {
            case .manhattan, .bronx: return FeeCheck.conEdGas
            case .brooklyn, .queens, .staten: return FeeCheck.nationalGridGas
            }
        }
    }

    enum Fuel: String, CaseIterable, Identifiable {
        case gas, electric
        var id: String { rawValue }
    }

    struct Utility: Equatable {
        let name: String
        /// Monthly customer charge, dollars.
        let fixed: Double
        /// Dollars per kWh (electric) or per therm (gas).
        let rate: Double
    }

    static let conEdElectric = Utility(name: "Con Edison", fixed: 20.17, rate: 0.3306)
    static let conEdGas = Utility(name: "Con Edison", fixed: 30.0, rate: 2.4902)
    static let nationalGridGas = Utility(name: "National Grid", fixed: 24.5, rate: 2.0296)

    /// Climate and scaling constants.
    enum K {
        static let cool = 1.1412186379928315
        static let heat = 0.8596491228070176
        static let mainElecHeat = 1.7266387726638772
        static let eSqHeat = 0.6
        static let eSqCool = 0.5
        static let eSqOther = 0.35
        static let ePpWater = 0.5
        static let ePpOther = 0.35
    }

    /// Spread of real NY apartments around the model (RECS 2020 backtest, p25 and p75).
    static let spreadLow = 0.656
    static let spreadHigh = 1.209

    /// NY apartment renters, weighted median floor area by bedroom count (RECS 2020).
    static func typicalSqft(bedrooms: Int) -> Double {
        [500, 700, 900, 1100][min(max(bedrooms, 0), 3)]
    }

    enum Use: String {
        case fridge, other, cool, heat, water
    }

    struct Covers: Equatable {
        var electricity = true
        var cookingGas = false
        var heat = false
        var hotWater = false

        var any: Bool { electricity || cookingGas || heat || hotWater }
    }

    struct Input: Equatable {
        var fee: Double
        var covers = Covers()
        var heatFuel = Fuel.gas
        var waterFuel = Fuel.gas
        var borough = Borough.manhattan
        var building = Building.apt5
        /// 0 is a studio; 3 means three or more.
        var bedrooms = 1
        var sqft: Double = 700
        /// False when `sqft` is the typical size for the bedroom count.
        var sqftGiven = false
        var people = 2
        var ac = true
    }

    enum Verdict: String {
        case below, typical, above, wellAbove

        var title: String {
            switch self {
            case .wellAbove: return "Well above typical"
            case .above: return "Above typical"
            case .typical: return "About typical"
            case .below: return "Below typical"
            }
        }

        var isHigh: Bool { self == .above || self == .wellAbove }
    }

    /// One end use's monthly quantity: kWh for electric parts, therms for gas parts.
    struct Part: Identifiable, Equatable {
        let use: Use
        let monthly: Double
        var id: String { use.rawValue }
    }

    struct Result: Equatable {
        let kwh: Double
        let therms: Double
        let eParts: [Part]
        let gParts: [Part]
        let eFixed: Double
        let gFixed: Double
        let electric: Utility
        let gas: Utility
        let eCost: Double
        let gCost: Double
        let typical: Double
        let lo: Double
        let hi: Double
        let pct: Double
        let diff: Double
        let annualGap: Double
        let verdict: Verdict
        /// False when the fee covers gas only: there is no usage spread for gas yet.
        let hasRange: Bool
    }

    private static func ratio(_ x: Double, _ typical: Double) -> Double {
        if x == 0 { return 1 }
        return min(4, max(0.25, x / typical))
    }

    /// Annual electricity use by end use, kWh.
    static func annualElectric(_ building: Building, sqft: Double, people: Double, ac: Bool,
                               spaceHeat: Bool, waterHeat: Bool) -> [Use: Double] {
        let t = building.params
        let rs = ratio(sqft, t.sqft), rp = ratio(people, t.people)
        var out: [Use: Double] = [:]
        out[.fridge] = t.eFridge
        out[.other] = t.eOther * pow(rs, K.eSqOther) * pow(rp, K.ePpOther)
        if ac { out[.cool] = t.eCool * K.cool * pow(rs, K.eSqCool) }
        if waterHeat { out[.water] = t.eWater * pow(rp, K.ePpWater) }
        if spaceHeat { out[.heat] = t.eHeat * K.mainElecHeat * K.heat * pow(rs, K.eSqHeat) }
        return out
    }

    /// Annual gas use by end use, therms. `.other` is cooking.
    static func annualGas(_ building: Building, sqft: Double, people: Double,
                          spaceHeat: Bool, waterHeat: Bool, cooking: Bool) -> [Use: Double] {
        let t = building.params
        let rs = ratio(sqft, t.sqft), rp = ratio(people, t.people)
        var out: [Use: Double] = [:]
        if spaceHeat { out[.heat] = t.gHeat * K.heat * pow(rs, K.eSqHeat) }
        if waterHeat { out[.water] = t.gWater * pow(rp, K.ePpWater) }
        if cooking { out[.other] = t.gOther * pow(rp, K.ePpOther) }
        return out
    }

    static func check(_ i: Input) -> Result {
        let people = Double(i.people)
        let e = annualElectric(i.building, sqft: i.sqft, people: people, ac: i.ac,
                               spaceHeat: i.heatFuel == .electric, waterHeat: i.waterFuel == .electric)
        let g = annualGas(i.building, sqft: i.sqft, people: people,
                          spaceHeat: i.heatFuel == .gas, waterHeat: i.waterFuel == .gas, cooking: true)

        // Which end uses the fee pays for, in display order.
        var eKeys: [Use] = [], gKeys: [Use] = []
        if i.covers.electricity {
            eKeys += [.fridge, .other]
            if i.ac { eKeys.append(.cool) }
        }
        if i.covers.heat { if i.heatFuel == .electric { eKeys.append(.heat) } else { gKeys.append(.heat) } }
        if i.covers.hotWater { if i.waterFuel == .electric { eKeys.append(.water) } else { gKeys.append(.water) } }
        if i.covers.cookingGas { gKeys.append(.other) }

        let ue = conEdElectric, ug = i.borough.gasUtility
        let eParts = eKeys.compactMap { key in e[key].map { Part(use: key, monthly: $0 / 12) } }
        let gParts = gKeys.compactMap { key in g[key].map { Part(use: key, monthly: $0 / 12) } }
        let kwh = eParts.reduce(0) { $0 + $1.monthly }
        let therms = gParts.reduce(0) { $0 + $1.monthly }

        let eFixed = eKeys.isEmpty ? 0 : ue.fixed
        let gFixed = gKeys.isEmpty ? 0 : ug.fixed
        let eCost = eFixed + ue.rate * kwh
        let gCost = gFixed + ug.rate * therms
        let typical = eCost + gCost
        let lo = eFixed + ue.rate * kwh * spreadLow + gCost
        let hi = eFixed + ue.rate * kwh * spreadHigh + gCost
        let pct = typical > 0 ? i.fee / typical - 1 : 0

        let verdict: Verdict
        if pct < -0.10 { verdict = .below }
        else if pct <= 0.10 { verdict = .typical }
        else if i.fee <= hi { verdict = .above }
        else { verdict = .wellAbove }

        return Result(kwh: kwh, therms: therms, eParts: eParts, gParts: gParts, eFixed: eFixed, gFixed: gFixed,
                      electric: ue, gas: ug, eCost: eCost, gCost: gCost, typical: typical, lo: lo, hi: hi,
                      pct: pct, diff: i.fee - typical, annualGap: (i.fee - typical) * 12,
                      verdict: verdict, hasRange: kwh > 0)
    }
}

/// The words around the numbers: labels, the peer description, and the letter.
/// Wording matches the web page.
enum FeeCheckText {
    private static let grouped: NumberFormatter = {
        let f = NumberFormatter()
        f.numberStyle = .decimal
        f.locale = Locale(identifier: "en_US")
        return f
    }()

    /// "$1,234": whole dollars, sign dropped.
    static func m0(_ x: Double) -> String {
        grouped.minimumFractionDigits = 0
        grouped.maximumFractionDigits = 0
        return "$" + (grouped.string(from: NSNumber(value: abs(x).rounded())) ?? "0")
    }

    /// "$12.34": dollars and cents, sign dropped.
    static func money(_ x: Double) -> String {
        grouped.minimumFractionDigits = 2
        grouped.maximumFractionDigits = 2
        return "$" + (grouped.string(from: NSNumber(value: abs(x))) ?? "0.00")
    }

    static func electricLabel(_ use: FeeCheck.Use) -> String {
        switch use {
        case .fridge: return "Refrigerator"
        case .other: return "Lights, appliances, electronics"
        case .cool: return "Air conditioning (yearly average)"
        case .heat: return "Electric heat (yearly average)"
        case .water: return "Electric water heater"
        }
    }

    static func gasLabel(_ use: FeeCheck.Use) -> String {
        switch use {
        case .heat: return "Gas heat (yearly average)"
        case .water: return "Gas water heater"
        default: return "Cooking gas"
        }
    }

    static func bedroomsText(_ bedrooms: Int) -> String {
        bedrooms == 0 ? "studio" : (bedrooms >= 3 ? "3-bedroom" : "\(bedrooms)-bedroom")
    }

    static func coverText(_ i: FeeCheck.Input) -> String {
        var parts: [String] = []
        if i.covers.electricity { parts.append("electricity") }
        if i.covers.cookingGas { parts.append("cooking gas") }
        if i.covers.heat { parts.append("\(i.heatFuel == .electric ? "electric" : "gas") heat") }
        if i.covers.hotWater { parts.append("hot water (\(i.waterFuel == .electric ? "electric" : "gas"))") }
        guard let last = parts.last else { return "" }
        return parts.count == 1 ? last : parts.dropLast().joined(separator: ", ") + " and " + last
    }

    static func homeText(_ i: FeeCheck.Input) -> String {
        let brs = bedroomsText(i.bedrooms)
        let sqft = grouped0(i.sqft)
        let size = i.sqftGiven ? "about \(sqft) sq ft" : "about \(sqft) sq ft, typical for a \(brs)"
        let ppl = i.people == 1 ? "1 person" : (i.people >= 6 ? "6 or more people" : "\(i.people) people")
        return "A \(brs) \(i.building.params.label) in \(i.borough.inSentence) (\(size)) with \(ppl)"
            + (i.ac ? ", using air conditioning." : ", no air conditioning.")
    }

    private static func grouped0(_ x: Double) -> String {
        grouped.minimumFractionDigits = 0
        grouped.maximumFractionDigits = 0
        return grouped.string(from: NSNumber(value: x)) ?? "\(Int(x))"
    }

    static func letter(_ i: FeeCheck.Input, _ r: FeeCheck.Result, name: String, address: String,
                       landlord: String, now: Date = Date()) -> String {
        let fmt = DateFormatter()
        fmt.locale = Locale(identifier: "en_US")
        fmt.dateFormat = "MMMM d, yyyy"
        let replyBy = now.addingTimeInterval(14 * 86_400)

        let who = landlord.trimmingCharacters(in: .whitespaces).isEmpty ? "Building management" : landlord.trimmingCharacters(in: .whitespaces)
        let nm = name.trimmingCharacters(in: .whitespaces).isEmpty ? "[Your name]" : name.trimmingCharacters(in: .whitespaces)
        let ad = address.trimmingCharacters(in: .whitespaces)

        var usage: [String] = []
        if r.kwh > 0 { usage.append("about \(Int(r.kwh.rounded())) kWh of electricity") }
        if r.therms > 0 { usage.append("about \(String(format: "%.1f", r.therms)) therms of gas") }
        var companies: [String] = []
        if r.kwh > 0 { companies.append(r.electric.name) }
        if r.therms > 0, !companies.contains(r.gas.name) { companies.append(r.gas.name) }
        let cos = companies.joined(separator: " and ")
        let ppl = i.people == 1 ? "1 person" : "\(i.people) people"

        var lines: [String] = []
        lines += [fmt.string(from: now), ""]
        lines += ["Dear \(who),", ""]
        lines += ["I'm writing about the flat energy fee for \(ad.isEmpty ? "my apartment" : ad). I pay \(m0(i.fee)) a month, and the fee covers \(coverText(i)).", ""]
        lines += ["I compared the fee with public data for similar homes. A \(bedroomsText(i.bedrooms)) \(i.building.params.label) in \(i.borough.inSentence) with \(ppl) typically uses \(usage.joined(separator: " and ")) a month. At \(cos)'s 2025 residential rates, that costs about \(m0(r.typical)) a month."
                  + (r.hasRange ? " Most similar homes pay between \(m0(r.lo)) and \(m0(r.hi))." : ""), ""]
        lines += ["My fee is about \(m0(r.diff)) a month above that, or about \(m0(r.annualGap)) a year.", ""]
        lines += ["Could you share how the fee is calculated, for example the building's actual energy cost for my unit? If the fee is higher than that cost, I'd ask that it be adjusted.", ""]
        lines += ["I'd appreciate a reply by \(fmt.string(from: replyBy)). Thank you for looking into it.", ""]
        lines += ["Sincerely,", nm]
        if !ad.isEmpty { lines.append(ad) }
        lines += ["", "Sources: U.S. Energy Information Administration, Residential Energy Consumption Survey 2020; \(cos) residential rates, 2025."]
        return lines.joined(separator: "\n")
    }
}

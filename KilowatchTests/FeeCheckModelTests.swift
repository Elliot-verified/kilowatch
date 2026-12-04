import XCTest
@testable import Kilowatch

/// Expected values come from running the web page's own JavaScript model
/// (web/index.html) in Node on the same inputs.
final class FeeCheckModelTests: XCTestCase {
    private func assertMatches(_ r: FeeCheck.Result, typical: Double, lo: Double, hi: Double, kwh: Double,
                               therms: Double, pct: Double, verdict: FeeCheck.Verdict,
                               file: StaticString = #filePath, line: UInt = #line) {
        XCTAssertEqual(r.typical, typical, accuracy: 0.0001, file: file, line: line)
        XCTAssertEqual(r.lo, lo, accuracy: 0.0001, file: file, line: line)
        XCTAssertEqual(r.hi, hi, accuracy: 0.0001, file: file, line: line)
        XCTAssertEqual(r.kwh, kwh, accuracy: 0.0001, file: file, line: line)
        XCTAssertEqual(r.therms, therms, accuracy: 0.0001, file: file, line: line)
        XCTAssertEqual(r.pct, pct, accuracy: 0.00001, file: file, line: line)
        XCTAssertEqual(r.verdict, verdict, file: file, line: line)
    }

    func testDefaultExampleElectricityOnly() {
        let r = FeeCheck.check(FeeCheck.Input(fee: 155))
        assertMatches(r, typical: 112.8935, lo: 80.9966, hi: 132.2728, kwh: 280.4705, therms: 0, pct: 0.37297, verdict: .wellAbove)
        XCTAssertEqual(r.eParts.map(\.use), [.fridge, .other, .cool])
        XCTAssertTrue(r.gParts.isEmpty)
        XCTAssertTrue(r.hasRange)
    }

    func testAllServicesGasHeatBrooklyn() {
        var i = FeeCheck.Input(fee: 320)
        i.covers = FeeCheck.Covers(electricity: true, cookingGas: true, heat: true, hotWater: true)
        i.borough = .brooklyn; i.building = .apt24; i.bedrooms = 2; i.sqft = 900; i.people = 3
        let r = FeeCheck.check(i)
        assertMatches(r, typical: 275.1185, lo: 231.407, hi: 301.6757, kwh: 384.3562, therms: 50.9363, pct: 0.16314, verdict: .wellAbove)
        XCTAssertEqual(r.gParts.map(\.use), [.heat, .water, .other])
        XCTAssertEqual(r.gas.name, "National Grid")
    }

    func testCookingGasOnlyHasNoRange() {
        var i = FeeCheck.Input(fee: 60)
        i.covers = FeeCheck.Covers(electricity: false, cookingGas: true, heat: false, hotWater: false)
        i.borough = .queens; i.bedrooms = 0; i.sqft = 500; i.people = 1; i.ac = false
        let r = FeeCheck.check(i)
        assertMatches(r, typical: 28.7668, lo: 28.7668, hi: 28.7668, kwh: 0, therms: 2.1023, pct: 1.08574, verdict: .wellAbove)
        XCTAssertFalse(r.hasRange)
    }

    func testElectricHeatAndWaterTownhouseBronx() {
        var i = FeeCheck.Input(fee: 400)
        i.covers = FeeCheck.Covers(electricity: true, cookingGas: false, heat: true, hotWater: true)
        i.heatFuel = .electric; i.waterFuel = .electric
        i.borough = .bronx; i.building = .sfa; i.sqft = 1500; i.sqftGiven = true; i.people = 4; i.ac = false
        let r = FeeCheck.check(i)
        assertMatches(r, typical: 349.4608, lo: 236.1847, hi: 418.2825, kwh: 996.0398, therms: 0, pct: 0.14462, verdict: .above)
        XCTAssertEqual(r.eParts.map(\.use), [.fridge, .other, .heat, .water])
    }

    func testVerdictThresholds() {
        XCTAssertEqual(FeeCheck.check(FeeCheck.Input(fee: 100)).verdict, .below)
        XCTAssertEqual(FeeCheck.check(FeeCheck.Input(fee: 115)).verdict, .typical)
        XCTAssertEqual(FeeCheck.check(FeeCheck.Input(fee: 130)).verdict, .above)
        XCTAssertEqual(FeeCheck.check(FeeCheck.Input(fee: 155)).verdict, .wellAbove)
    }

    func testLargeHouseholdNoAC() {
        var i = FeeCheck.Input(fee: 70)
        i.borough = .staten; i.bedrooms = 3; i.sqft = 1100; i.people = 6; i.ac = false
        assertMatches(FeeCheck.check(i), typical: 128.2791, lo: 91.0896, hi: 150.8739, kwh: 327.0087, therms: 0, pct: -0.45431, verdict: .below)
    }

    func testWordingMatchesWebPage() {
        let i = FeeCheck.Input(fee: 155)
        let r = FeeCheck.check(i)
        XCTAssertEqual(FeeCheckText.m0(r.diff), "$42")
        XCTAssertEqual(FeeCheckText.m0(r.annualGap), "$505")
        XCTAssertEqual(FeeCheckText.homeText(i),
                       "A 1-bedroom apartment in a building with 5+ units in Manhattan (about 700 sq ft, typical for a 1-bedroom) with 2 people, using air conditioning.")
        var all = i
        all.covers = FeeCheck.Covers(electricity: true, cookingGas: true, heat: true, hotWater: true)
        all.waterFuel = .electric
        XCTAssertEqual(FeeCheckText.coverText(all), "electricity, cooking gas, gas heat and hot water (electric)")

        let now = ISO8601DateFormatter().date(from: "2026-12-04T17:00:00Z")!
        let letter = FeeCheckText.letter(i, r, name: "", address: "Apt 4B, 210 W 107th St", landlord: "", now: now)
        XCTAssertTrue(letter.hasPrefix("December 4, 2026\n\nDear Building management,"))
        XCTAssertTrue(letter.contains("I pay $155 a month, and the fee covers electricity."))
        XCTAssertTrue(letter.contains("typically uses about 280 kWh of electricity a month. At Con Edison's 2025 residential rates, that costs about $113 a month. Most similar homes pay between $81 and $132."))
        XCTAssertTrue(letter.contains("My fee is about $42 a month above that, or about $505 a year."))
        XCTAssertTrue(letter.contains("I'd appreciate a reply by December 18, 2026."))
        XCTAssertTrue(letter.contains("Sincerely,\n[Your name]\nApt 4B, 210 W 107th St"))
    }
}

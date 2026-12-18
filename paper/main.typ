// Every result below is read from results.json or mde.json; prose that depends on a result is guarded by an assert.
#let r = json("/results/results.json")
#let D = json("/results/mde.json")
#let T = r.tests.fold((:), (acc, t) => { acc.insert(t.label, t); acc })

// ---------- formatting ----------
#let fmt(x, d: 3) = {
  if x == none { return "—" }
  let y = calc.round(calc.abs(x), digits: d)
  let parts = str(y).split(".")
  let frac = if parts.len() > 1 { parts.at(1) } else { "" }
  while frac.len() < d { frac += "0" }
  let body = if d > 0 { parts.at(0) + "." + frac } else { parts.at(0) }
  if x < 0 and y > 0 { "−" + body } else { body }
}
#let sg(x, d: 3) = if x == none { "—" } else if x > 0 { "+" + fmt(x, d: d) } else { fmt(x, d: d) }
#let int(n) = {
  let s = str(n)
  let out = ""
  for (i, c) in s.clusters().enumerate() {
    if i > 0 and calc.rem(s.len() - i, 3) == 0 { out += "," }
    out += c
  }
  out
}
#let pe(p) = if p == none { "—" } else if p < 0.001 { "< 0.001" } else { "= " + fmt(p) }
#let pv(p) = if p == none { "—" } else if p < 0.001 { "< 0.001" } else { fmt(p) }
#let ci(t, f: sg) = if t.ci_low == none or t.ci_high == none { "—" } else { [[#f(t.ci_low), #f(t.ci_high)]] }
#let ps(t) = [_p_ #pe(t.p1) and #pv(t.p2)]
#let words = ("zero", "one", "two", "three", "four", "five", "six", "seven", "eight", "nine", "ten")
#let nw(n) = if n < words.len() { words.at(n) } else { str(n) }
#let yr(d) = d.slice(0, 4)
#let months = ("01": "January", "02": "February", "03": "March", "04": "April", "05": "May", "06": "June",
               "07": "July", "08": "August", "09": "September", "10": "October", "11": "November", "12": "December")
#let dt(s) = {
  let p = s.split("-")
  let d = p.at(2)
  (if d.starts-with("0") { d.slice(1) } else { d }) + " " + months.at(p.at(1)) + " " + p.at(0)
}
#let Ks = $K^*$

// ---------- derived values ----------
#let M = T.main
#let F = T.friday_did
#let FA = T.friday_did_all_days
#let robust = r.tests.filter(t => t.role == "robust")
#let rsig = robust.filter(t => t.significant)
#let full = r.by_year.filter(y => y.n_expiry >= 20)
#let late = r.by_year.filter(y => y.year >= 2024)
#let E = r.example_day
#let pct(x) = fmt(100 * x, d: 1) + "%"
#let SU = r.summary
#let ND = T.net_of_drift
#let MO = T.monthly_expiry
#let WK = T.weekly_expiry
#let LK = T.local_k
#let FL = T.friday_did_local
#let BP = T.main_bps
#let posthoc = r.tests.filter(t => t.role == "exploratory")
#let mde_pts = D.mde_g * 50
#let near(a) = { let k = r.distribution.edges.position(e => e == 0); a.at(k - 1) + a.at(k) }

// the prose below says these things; stop the build if the results ever disagree
#assert(not M.significant and M.effect < 0 and M.ci_low < 0 and M.ci_high > 0 and M.ci_high < D.mde_g)
#assert(M.p1 > 0.05 and M.p2 < 0.05)
#assert(SU.expiry.put_below > 0.5 and SU.expiry.pain_below > 0.5 and SU.expiry.call_below < 0.5 and not T.k_call.significant)
#assert(rsig.map(t => t.label) == ("pull", "k_put", "k_max_pain") and rsig.all(t => t.effect < 0 and t.ci_high < 0))
#assert(robust.filter(t => not t.significant).all(t => t.ci_low < 0 and t.ci_high > 0))
#assert(not T.dose.significant and not T.landing.significant and T.dose.p1 > 0.05 and T.landing.p1 > 0.05)
#assert(F.n_expiry <= 5 and not FA.significant and FA.p1 > 0.05 and FA.p2 < 0.05 and FA.ci_low < 0)
#assert(not F.thursday.significant and not FA.thursday.significant and not FL.thursday.significant)
#assert(full.filter(y => y.effect < 0).len() > full.len() / 2)
#assert(late.all(y => y.n_expiry < 15))
#assert(E.k_star < E.i1300)
#assert(near(r.distribution.expiry) < near(r.distribution.other))
#assert(not ND.significant and ND.effect < 0 and ND.drift.effect > 0 and ND.drift.p1 < 0.05)
#assert(calc.abs(SU.expiry.above - 0.5) < 1 / 10 and calc.abs(SU.other.above - 0.5) < 1 / 10)  // "about half"
#assert(not MO.significant and not WK.significant and MO.effect < 0 and WK.effect < 0)
#assert(not LK.significant and LK.ci_low < 0 and LK.ci_high > 0 and LK.n_expiry > 2 * M.n_expiry)
#assert(not FL.significant and FL.ci_low < 0 and FL.ci_high > 0 and FL.n_expiry > 50)
#assert(BP.significant and BP.ci_high < 0)
#assert(posthoc.filter(t => t.significant).map(t => t.label) == ("main_bps",))
#assert(r.filters.last().expiry == M.n_expiry and r.filters.last().other == M.n_other)

#metadata((main_sig: M.significant,)) <headline>

// ---------- layout ----------
#set document(title: "Is the TAIEX Pinned to the Largest Open-Interest Strike at Option Expiry?", author: "Droppey")
#set page(paper: "a4", margin: (x: 2.6cm, y: 2.7cm), numbering: "1")
#set text(font: "New Computer Modern", size: 11pt, lang: "en")
#set par(justify: true, first-line-indent: 1.4em, leading: 0.62em, spacing: 0.62em)
#set heading(numbering: (..nums) => nums.pos().map(str).join("."))
#show heading.where(level: 1): it => block(above: 1.5em, below: 0.8em, text(size: 11.5pt, it))
#show heading.where(level: 2): it => block(above: 1.2em, below: 0.7em, text(size: 11pt, style: "italic", weight: "regular", it))
#set footnote.entry(separator: line(length: 4cm, stroke: 0.5pt))
#show figure.caption: set text(size: 9.5pt)
#show figure.caption: set align(left)
#show figure.where(kind: table): set figure.caption(position: top)
#set figure(placement: auto, gap: 0.9em)
#set table(stroke: none, inset: (x: 5pt, y: 3.5pt))
#show table: set text(size: 9.5pt)
#let rule(w) = table.hline(stroke: w)
#let note(body) = block(width: 100%, above: 0.7em, {
  set align(left)
  set par(justify: true, first-line-indent: 0em)
  text(size: 8.5pt, body)
})
#let panel(n, body) = table.cell(colspan: n, align: left, inset: (top: 6pt, bottom: 3pt), emph(body))

#align(center)[
  #text(size: 15pt, weight: "bold")[Is the TAIEX Pinned to the Largest \ Open-Interest Strike at Option Expiry?]
  #v(0.9em)
  Droppey#footnote[The accompanying code (#link("https://github.com/droppey/txo-expiry-pinning")[github.com/droppey/txo-expiry-pinning]) downloads the raw data, rebuilds every number, table, and figure in this paper, and compiles it with one command. Data run from #dt(r.meta.start) to #dt(r.meta.end). A companion website in Chinese (#link("https://droppey.github.io/txo-expiry-pinning/")[droppey.github.io/txo-expiry-pinning]) shows the same results.]
  #v(0.3em)
  #text(size: 10pt)[December 2026]
]
#v(0.8em)
#pad(x: 2.2em)[
  #set text(size: 9.8pt)
  #set par(first-line-indent: 0em)
  *Abstract.* Traders in Taiwan say that on option expiry days the TAIEX is drawn to the strike with the largest open interest. TAIEX options settle on the average of the index over the last half hour of trading. Using intraday index data and daily open interest for #int(r.meta.n_expiry) expiry days from #yr(r.meta.start) to #yr(r.meta.end), I compare how far the index moves toward that strike between 13:00 and the settlement average on expiry days and on other days. The pre-specified main test finds no pull: expiry days move #sg(M.effect) strike gaps relative to other days (95 percent interval #ci(M)#[;] Welch _p_ #pe(M.p1) and randomization _p_ #pe(M.p2), where the design requires both below 0.05). The upper end of the interval lies below the smallest effect the design could detect, #fmt(D.mde_g, d: 2) gaps or about #fmt(mde_pts, d: 0) index points, fixed before the expiry days were examined. Three of nine robustness checks give significant negative estimates, which reflect volatility and upward drift on expiry afternoons rather than a push away from the target. A second question, whether Fridays drew closer after Friday weekly options began in 2025, cannot be answered with the pre-specified sample, which keeps only #nw(F.n_expiry) post-reform Friday. Post hoc checks added after an outside review, including a target restricted to strikes near the index that keeps the recent years, find no pull on expiry days and no change on Fridays.
  #v(0.4em)
  *JEL:* G13, G14. #h(1em) *Keywords:* option expiration, pinning, settlement price, TAIEX options.
]

= Introduction

Stock prices cluster at option strike prices on expiration dates, an effect attributed to the hedging of option market makers and to manipulation by traders who hold options @ni2005. Market makers who are long options and delta-hedge buy when the price falls below a strike and sell when it rises above it, which can push the price toward the strike @avellaneda2003. Index futures can show the same pattern @golez2012. Expiration days have long been associated with unusual index moves near the settlement time @stoll1987, and in Taiwan there is evidence of attempts to mark the close on futures expiration days @chow2013.

Taiwan's index options are a useful case for three reasons. They are among the most heavily traded index options in Asia, with weekly expiries since 2012. Their final settlement price is not one closing print but an average over the last half hour, which should make a pull harder. And in 2025 the exchange added options expiring on Fridays, turning a day that had never been an expiry day into one.

The question here, fixed in a design document committed before any result was computed (commit 8bb4c02), is whether the index moves toward the strike with the largest open interest during the settlement window more on expiry days than on other days. It does not; the estimate points slightly away, though not significantly.

= Institutional background

The final settlement price of TAIEX options is the simple average of every index quote after 13:00:00 up to 13:25:00, plus the closing index at 13:30 @taifex2026. Between 13:25 and 13:30 the stock market is in its closing call auction and the published index does not change. Computing this average from the exchange's intraday index data reproduces the official settlement price, rounded to the nearest point, on all #int(r.meta.n_expiry) expiry days in the sample. Weekly options expiring on Wednesdays were added to the monthly contracts, which expire on the third Wednesday, in November 2012. Weekly options expiring on Fridays were listed on 27 June 2025; the first of them expired on #dt(r.meta.reform). When an expiry day is a holiday, expiry moves to the next trading day.

= Data

*Index.* The TAIEX every five seconds (every fifteen or ten seconds before 29 December 2014) from the Taiwan Stock Exchange, from 12:55 to 13:30 on every trading day from #dt(r.meta.start) to #dt(r.meta.end): #int(r.meta.n_days) days.

*Open interest.* Daily open interest by strike for every TAIEX option contract from the Taiwan Futures Exchange, regular session only. The expiry calendar comes from the last day each contract appears; every expiry has an official settlement price, and the calendar follows the holiday rule above without exception.

*Target strike.* For each day, $K^*$ is the strike with the largest combined call and put open interest at the previous close, summed over the contracts with the nearest expiry. On expiry days these are the contracts that expire that day. @tab-sample shows how the exclusion rules of @sec-method narrow the #int(r.meta.n_days) days to the main sample, and describes it in index points.

#let fl = r.filters
#let frow(name, i) = (name, int(fl.at(i).expiry), int(fl.at(i).other))
#let srow(name, k, d: 1) = (name, ..(SU.expiry, SU.other).map(g => if d == 0 { int(calc.round(g.at(k))) } else { fmt(g.at(k), d: d) }))
#figure(
  block(width: 100%)[#table(
    columns: (1fr, auto, auto),
    align: (left, right, right),
    rule(0.8pt),
    table.header([], [Expiry days], [Other days]),
    rule(0.5pt),
    panel(3)[Days remaining after each rule],
    ..frow([All trading days], 0), ..frow([Drop intraday data gaps over five minutes], 1),
    ..frow([Drop days with no open interest at the previous close], 2), ..frow([Drop open interest under a fifth of the yearly median], 3),
    ..frow([Drop index within 0.05 gaps of $K^*$ at 13:00], 4), ..frow([Drop index more than two gaps from $K^*$: main sample], 5),
    panel(3)[Main sample, index points],
    ..srow([Index at 13:00, mean], "index", d: 0), ..srow([Strike gap $g$ at $K^*$, mean], "g"),
    ..srow([Distance $|K^* - I|$, mean], "dist"), ..srow([Distance $|K^* - I|$ before the two-gap rule, median], "dist_all_median"),
    ..srow([Move $S - I$, mean], "move_mean", d: 2), ..srow([Move $S - I$, standard deviation], "move_sd"),
    panel(3)[Main sample, direction],
    ..srow([Share of days with $K^*$ above $I$], "above", d: 3),
    rule(0.8pt),
  )
  #note[Rules apply in order; each row counts the days left after it. The median distance before the two-gap rule uses every day that passes the first four rules.]],
  caption: [Sample construction and summary statistics.],
) <tab-sample>

#figure(
  image("fig1_example.svg", width: 100%),
  caption: [The index on the example day, chosen before any result was seen: the monthly expiry in November 2026. The gray band is the averaging window; the dashed line is the settlement average.],
) <fig-example>

= Method <sec-method>

== The measure

Let $I$ be the index at 13:00, $S$ the settlement average computed by the exchange's rule (on other days, the same average), and $g$ the gap between adjacent strikes at $K^*$, mostly 50 points. The move toward the target is
$ m = (S - I) dot "sign"(K^* - I) \/ g , $
positive when the index moves toward $K^*$ and negative when it moves away. Unlike the change in distance to $K^*$, $m$ is not pushed down by volatility alone: a day that moves past the target still counts as a move toward it. Days that start within 0.05 gaps of $K^*$ are left out, since any move is then away from it.

The main sample keeps days on which the index at 13:00 is within two gaps of $K^*$; a target farther away cannot be reached in half an hour. It contains #int(M.n_expiry) expiry days and #int(M.n_other) other days. Days are also dropped when open interest is under a fifth of its yearly median or the intraday data have a gap of more than five minutes.

== Tests

The main test compares the mean of $m$ on expiry days with that on other days. The first _p_-value is from Welch's _t_-test @welch1947. The second comes from reassigning the expiry label at random within each calendar year 10,000 times. Shuffling the raw difference understates the _p_-value when the smaller group is the noisier one, as expiry days are here; a result counts as significant only if both are below 0.05, so the Welch test binds. Confidence intervals come from a bootstrap that resamples whole weeks, except for the regression-based tests below (concentration, the Friday difference in differences and, in @sec-posthoc, net of drift), whose intervals use the normal approximation around the regression standard errors.

Before the expiry days were examined, the smallest detectable effect was computed from the other days alone: add a constant to the $m$ of #int(D.n_expiry_assumed) randomly chosen days and find the smallest constant that both tests detect 80 percent of the time. It is #fmt(D.mde_g, d: 2) gaps (commit f385b58): about #fmt(mde_pts, d: 0) index points at the usual 50-point gap, or between #fmt(SU.mde_bps.at(0), d: 1) and #fmt(SU.mde_bps.at(1), d: 1) basis points of the index across the main sample. The calculation treats expiry days as noisy as other days; they turned out to be noisier, so the realized test is less powerful than this figure suggests. A correction to the settlement window, described in @sec-changes, was made after the first look at the results; the detectable effect was recomputed with it and did not change.

Three secondary tests were specified. Whether more concentrated open interest goes with a larger pull, regressing $m$ on concentration and the 13:00 distance to $K^*$ on expiry days. Whether the index ends within half a gap of $K^*$ more often on expiry days. And a difference in differences: did Fridays move toward $K^*$ more after Friday expiries began, relative to Mondays and Tuesdays? Holiday-shifted expiry days are left out of non-expiry cells (comparison days, pre-reform Fridays, and Thursdays in the companion Thursday check, whose post period starts on the Thursday before the first Friday expiry when Friday contracts became the nearest expiry). Because serial correlation can cause conventional difference-in-differences standard errors to over-reject @bertrand2004, the first _p_-value clusters standard errors by calendar week, and the second _p_-value compares the estimate with the same estimate at weekly placebo reform dates from 2018 onward, each with a window as long as the real one and ending before the reform.

= Results

== Expiry days are not pulled toward the target

Expiry days move #sg(M.effect) gaps toward $K^*$ relative to other days (95 percent interval #ci(M)#[;] #ps(M)), so the estimate points away from the target and is not significant. The interval's upper end, #sg(M.ci_high), already excludes a pull of #fmt(D.mde_g, d: 2) gaps, the detectable effect fixed in advance. The distribution of $m$ shows why (@fig-dist). Expiry days move more in the last half hour: #pct(near(r.distribution.expiry)) of them stay within a quarter gap of where they started, against #pct(near(r.distribution.other)) of other days, but they move away from $K^*$ about as often as toward it.

#figure(
  image("fig2_distribution.svg", width: 100%),
  caption: [Share of days by move toward $K^*$, in strike gaps, main sample. Bins of a quarter gap; the few days beyond three gaps are not shown.],
) <fig-dist>

Neither secondary test on expiry days finds anything. Concentration of open interest has a slope of #sg(T.dose.effect) (#ps(T.dose)), and the share of days ending within half a gap of $K^*$ differs by #sg(100 * T.landing.effect, d: 1) percentage points (#ps(T.landing)). Year by year, in the #nw(full.len()) years with at least twenty expiry days in the main sample, #nw(full.filter(y => y.effect < 0).len()) show expiry days moving away from the target (@fig-year).

== The Friday reform cannot be tested as planned

The main sample keeps only #nw(F.n_expiry) Friday expiry day after the reform. The reason is that $K^*$ has drifted away from the index. In recent years the largest open interest often sits at deep out-of-the-money puts written when the index was much lower; on the example day $K^*$ was #int(calc.round(E.i1300 - E.k_star)) points below the index (@fig-example). The main sample shrinks to #late.map(y => str(y.n_expiry) + " expiry days in " + str(y.year)).join(", "). The pre-specified difference in differences is reported in @tab-tests but carries no information.

As a post hoc check, the same test on all days regardless of distance gives #sg(FA.effect) gaps (95 percent interval #ci(FA)#[;] #ps(FA)) from #FA.n_expiry post-reform Fridays: not significant (@fig-did). Its placebo _p_-value is not informative: $m$ is several times noisier in 2025 and 2026 than in the placebo windows, which all end before the reform. Thursdays, whose nearest contract also changed with the reform (it became the next day's Friday contract), give #sg(FA.thursday.effect) (#ps(FA.thursday)).

#figure(
  image("fig3_did.svg", width: 100%),
  caption: [Monthly mean move toward $K^*$ on Fridays and on Mondays and Tuesdays, all days (post hoc). The vertical line marks the first Friday expiry.],
) <fig-did>

#figure(
  image("fig4_by_year.svg", width: 100%),
  caption: [Mean move toward $K^*$ on expiry days minus other days, by year, main sample. Hollow markers are years with fewer than twenty expiry days, labeled with their number of expiry days; from 2024 on, fewer than fifteen remain.],
) <fig-year>

= Robustness

Nine checks vary one choice of the main test (@tab-tests). Six leave the conclusion unchanged. The other three pass both tests with negative estimates: measuring the change in distance instead of $m$ (#sg(rsig.at(0).effect)), and using the strike with the largest put open interest (#sg(rsig.at(1).effect)) or the maximum-pain strike (#sg(rsig.at(2).effect)) as the target. They do not show the index being pushed away. The change in distance falls with volatility alone, and expiry afternoons are more volatile. The three alternative targets (largest call open interest, largest put open interest, and maximum pain) keep the pre-specified main sample selected by the distance to global $K^*$, without re-filtering days within 0.05 gaps of (or beyond two gaps from) the alternative target. In that sample the largest-put strike lies below the index on #pct(SU.expiry.put_below) of expiry days and the maximum-pain strike on #pct(SU.expiry.pain_below), so negative estimates for both mostly reflect upward drift on expiry afternoons (@sec-posthoc); the largest-call strike, below the index on only #pct(SU.expiry.call_below), gives #sg(T.k_call.effect). With many checks, a few passes are also expected by chance @harvey2016. What the checks do support is the absence of a pull.

= Post hoc checks <sec-posthoc>

After the paper was first published, an outside review raised points that the pre-specified tests do not address. The checks below answer them. Each was defined in code before it was run, but after the main results were known, so all are exploratory; they are in the post hoc panel of @tab-tests.

*Drift.* Expiry afternoons rise more than other afternoons. Regressing the raw move $(S - I) \/ g$ on an expiry indicator, the side of $K^*$ and their product gives an expiry-day drift of #sg(ND.drift.effect) gaps (_p_ #pe(ND.drift.p1), standard errors clustered by week). Because $K^*$ lies above the index on about half of the days in both groups (#pct(SU.expiry.above) of expiry days, #pct(SU.other.above) of other days), the drift hardly moves the main estimate. The product term, which is the move toward $K^*$ with days above and below it weighted equally, is #sg(ND.effect) (95 percent interval #ci(ND)#[;] #ps(ND)).

*Monthly and weekly expiries.* On the monthly expiry, when TAIEX futures settle on the same average and positions are larger, the estimate is #sg(MO.effect) from #MO.n_expiry days (#ps(MO)); weekly expiries give #sg(WK.effect) (#ps(WK)). Neither passes both tests, and both point the same way as the main estimate.

*A local target.* $K^*$ is often a deep out-of-the-money put whose hedge hardly changes on the final afternoon, and the models of pinning work through options near the money. Taking instead the strike with the largest open interest within five gaps of the 13:00 index keeps #int(LK.n_expiry) expiry days and #int(LK.n_other) other days, recent years included, and gives #sg(LK.effect) (#ci(LK)#[;] #ps(LK)). With this target the Friday difference in differences has #FL.n_expiry post-reform Fridays and gives #sg(FL.effect) (#ci(FL)#[;] #ps(FL)): Fridays did not move closer to the target after the reform. Thursdays give #sg(FL.thursday.effect) (#ps(FL.thursday)); as with the all-days Friday check, the unstudentized placebo-date _p_-values for the local-target difference in differences are not informative because $m$ is much noisier in 2025 and 2026 than in the pre-reform placebo windows.

*Scale.* The strike gap stayed at 50 points for most of the sample while the index rose several-fold, so a gap became a smaller share of the index and $m$ became much noisier. Measured in basis points of the index, which weights the early years more, the estimate is #sg(BP.effect, d: 2) basis points (#ci(BP, f: x => sg(x, d: 2))#[;] #ps(BP)) and passes both tests, again pointing away from the target rather than toward it. Like the negative robustness checks, this is no evidence of a pull, and as one of #nw(posthoc.len()) post hoc tests it is read with the same caution.

#let lbl = (
  main: "Expiry vs other days", friday_did: "Friday reform (Fri vs Mon–Tue)", dose: "Open-interest concentration (slope)",
  landing: "Ends within half a gap (pp)", all_days: "No distance limit at 13:00", pull: "Change in distance",
  tue_thu_control: "Tuesdays and Thursdays as control", k_call: "Target: largest call OI", k_put: "Target: largest put OI",
  k_max_pain: "Target: maximum pain", since_2018: "From 2018", d0_le_1: "Within one gap at 13:00",
  d0_le_3: "Within three gaps at 13:00", friday_did_all_days: "Friday reform, all days",
  net_of_drift: "Net of expiry-day drift", monthly_expiry: "Monthly expiries only", weekly_expiry: "Weekly expiries only",
  local_k: "Local target (within five gaps)", friday_did_local: "Friday reform, local target",
  main_bps: "Move in basis points",
)
#let scale(t) = if t.label == "landing" { 100 } else { 1 }
#let sc(k, x) = if x == none { none } else { k * x }
#let ci_cell(t, k: 1) = if t.ci_low == none or t.ci_high == none { "—" } else { [#sg(sc(k, t.ci_low)), #sg(sc(k, t.ci_high))] }
#let n(t) = if t.n_other == none { int(t.n_expiry) } else if t.label.starts-with("friday") { str(t.n_expiry) + " Fri" } else { int(t.n_expiry) + " / " + int(t.n_other) }
#let trow(t, name) = (name, sg(sc(scale(t), t.effect)), ci_cell(t, k: scale(t)), pv(t.p1), pv(t.p2), n(t))
#let thu(t) = ([#h(1em)Thursdays instead], sg(t.thursday.effect), ci_cell(t.thursday), pv(t.thursday.p1), pv(t.thursday.p2), str(t.thursday.n_expiry) + " Thu")
#figure(
  block(width: 100%)[#table(
    columns: (1fr, auto, auto, auto, auto, auto),
    align: (left, right, right, right, right, right),
    rule(0.8pt),
    table.header([Test], [Effect], [95% interval], [_p_ (test)], [_p_ (random.)], [_n_]),
    rule(0.5pt),
    panel(6)[Main test],
    ..trow(M, lbl.main),
    panel(6)[Secondary tests],
    ..trow(F, lbl.friday_did), ..thu(F), ..trow(T.dose, lbl.dose), ..trow(T.landing, lbl.landing),
    panel(6)[Robustness],
    ..robust.map(t => trow(t, lbl.at(t.label))).flatten(),
    panel(6)[Post hoc],
    ..posthoc.map(t => if t.label.starts-with("friday") { trow(t, lbl.at(t.label)) + thu(t) } else { trow(t, lbl.at(t.label)) }).flatten(),
    rule(0.8pt),
  )
  #note[The first _p_-value is from Welch's _t_-test except where noted: a two-proportion _z_-test for ending within half a gap, regression standard errors (HC1) for concentration, and standard errors clustered by week for the Friday rows and net of drift; those regression rows also take their intervals from the standard errors. Confidence intervals and regression _p_-values are omitted (—) when any difference-in-differences cell has fewer than two observations, because the cell variance is unestimable. Effects in strike gaps toward $K^*$, expiry days minus other days, except: concentration is the slope per unit share of open interest at $K^*$; ending within half a gap is a difference in percentage points and, unlike the other rows, also keeps days within 0.05 gaps of $K^*$, hence its larger _n_; net of drift is the coefficient on expiry × side of $K^*$ described in @sec-posthoc; the basis-point row is in basis points of the index; the Friday rows are difference-in-differences estimates with _n_ counting post-reform Fridays or Thursdays. The second _p_-value randomizes expiry labels within years, concentration within years, or the reform date. Significant means both _p_-values below 0.05; significant rows: #(rsig + posthoc.filter(t => t.significant)).map(t => lbl.at(t.label)).join(", ").]],
  caption: [Every test.],
) <tab-tests>

= Changes to the plan <sec-changes>

Three changes were made after the design was committed. Two came before any result was seen. The reform date was moved from 27 June 2025, the listing date, to #dt(r.meta.reform), the first Friday expiry, after the data showed no Friday contract expiring on the earlier dates. A calendar check that required exactly two expiries a week after the reform was replaced by the holiday rule, because Friday holidays move expiry to Monday. The third came after the first look at the results: the settlement average had included the 13:00:00 quote, which the exchange's rule excludes. With the correction, the computed average matches the official price on every expiry day; all results were recomputed, every verdict stayed the same, and estimates changed only in the third decimal place.

After publication, an outside review led to the post hoc checks of @sec-posthoc, @tab-sample, and corrections to wording: the abstract had said a pull could only happen in the settlement window, although a push before 13:00 also moves the average. None of this changes a pre-specified result. A later audit found that holiday-shifted expiry days had remained in the difference-in-differences comparison days (and in @fig-did), in pre-reform Fridays, and in post-reform Thursdays of the companion Thursday check; that Thursday's post period began one day after Thursday's nearest contract had already switched to Friday; and that a difference-in-differences cell with a single observation has zero residual and an unestimable cluster-robust standard error. Holiday-shifted expiry days are now excluded consistently, Thursday's post period begins on the Thursday before the reform, and intervals and regression _p_-values are omitted when any cell has fewer than two observations; no verdict changed.

= Limitations

Most expiry days are Wednesdays, so the main comparison also compares Wednesdays with other days; using only Tuesdays and Thursdays as the comparison gives a similar estimate. The measure covers only the last half hour; a push earlier in the day would not be seen. The target is defined by total open interest at the previous close, which misses intraday positions and the night session. Total open interest does not say whether market makers are net long or net short options at $K^*$: long positions would pull the index toward the strike and short positions push it away, so an average near zero could hide both. Even a difference between expiry days and other days would not say who caused it. And the shrinking main sample means the recent, high-volume years contribute little to the main test.

= Conclusion

From #yr(r.meta.start) to #yr(r.meta.end), the TAIEX did not move toward the strike with the largest open interest during the settlement window of option expiry days, compared with other days, and the confidence interval excludes a pull as small as #fmt(D.mde_g, d: 2) strike gaps. A half-hour averaging window appears to leave little room for pinning. Whether the new Friday expiries changed this could not be answered with the sample fixed in advance, and the post hoc answer is no clearer.

// hayagriva prints "Estimates?." and "Options.”." in this style; drop the stray periods
#show bibliography: it => { show "?.": "?"; show regex("\.”\."): ".”"; it }
#bibliography("refs.bib", title: "References", style: "chicago-author-date")

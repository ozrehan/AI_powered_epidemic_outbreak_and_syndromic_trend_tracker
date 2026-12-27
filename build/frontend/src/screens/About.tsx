// About the data — the ONE place long explanations live. Working
// screens stay short; this page carries the sources, dates, limits
// and licences.
import HeroCard from '../components/HeroCard'
import { Card, CardContent, CardHeader, CardTitle } from '../components/ui/card'
import { Separator } from '../components/ui/separator'

export default function About() {
  return (
    <div className="mx-auto w-full max-w-5xl space-y-5 p-4 sm:p-6">
      <HeroCard
        eyebrow="Sources · dates · limits"
        pill="About the data"
        title="About the data"
        text="Every number on the working screens shows its source and date. This page is the full record behind those labels."
      />

      <Separator />

      <Card className="depth-card tilt-3d">
        <CardHeader>
          <CardTitle>Sources</CardTitle>
        </CardHeader>
        <CardContent>
          <ul className="list-disc space-y-1 pl-5 text-sm text-ink-soft">
            <li>
              <b>Case data — EpiClim</b> (weekly district-wise epidemic dataset, IDSP data
              2009–2022, 791 districts). Zenodo record 14580510. Downloaded and cleaned to
              epiclim_clean.csv. This is the source for the trend, forecast and risk colours.
            </li>
            <li>
              <b>Forecasts — gradient boosting for outbreak probability</b>{' '}
              (model hgb_outbreak_prob_v1). The prototype used Prophet as the main forecaster
              with XGBoost as a second opinion, but they lost to predicting zero on Maharashtra
              dengue (2021 MAE: predicting zero 8.94 vs Prophet 14.1 cases/week), so the
              product no longer uses them for forecasting.
            </li>
            <li>
              <b>Nipah / AES clusters</b> — flagged from Acute Encephalitis Syndrome reports in
              EpiClim (cases vs an 8-week baseline). These are clusters to <b>investigate</b>,
              never confirmed Nipah. Confirmed Nipah history (11 outbreaks, 2001–2026, 113
              cases, 78 deaths) is tracked separately in nipah_outbreaks_india.csv.
            </li>
            <li>
              <b>Hospital beds</b> — only beds a hospital itself reports, with the time it was
              reported. No bed total is estimated from forecast cases anywhere in this app.
              Government bed totals (Maharashtra 62,289; Telangana 21,612; India 8,18,661 as on
              31 March 2023, Health Dynamics) are <b>not</b> shown as free beds.
            </li>
            <li>
              <b>Clinic reports</b> — filed by clinics through the Report screen (POST
              /clinic/reports) and queued on the device when offline.
            </li>
          </ul>
        </CardContent>
      </Card>

      <Card className="depth-card tilt-3d">
        <CardHeader>
          <CardTitle>Map shapes — provisional</CardTitle>
        </CardHeader>
        <CardContent>
          <p className="text-sm text-ink-soft">
            District boundaries come from{' '}
            <code className="text-xs">india_districts.geojson</code> (786 drawn districts, 36
            states/UTs), sourced from BharAtlas &ldquo;Districts (2026)&rdquo; — LGD via NIC
            Bharatmaps, updated 6 Dec 2026, CC-BY-4.0. The file was simplified in the repo
            (Shapely 0.006°) from the 121.8 MB download. Six Ladakh districts created 27 Apr
            2026 (Sham, Changthang, Nubra, Zanskar, Drass, Sankoo) are in the LGD list but
            have no drawn geometry yet, so Ladakh is drawn as Leh + Kargil. State outlines are
            dissolved from the same file, so state and district borders agree. The Admin
            screen&rsquo;s district mapping review lists every name that does not match the case
            data.
          </p>
        </CardContent>
      </Card>

      <Card className="depth-card tilt-3d">
        <CardHeader>
          <CardTitle>Limits — read before acting</CardTitle>
        </CardHeader>
        <CardContent>
          <ul className="list-disc space-y-1 pl-5 text-sm text-ink-soft">
            <li>
              <b>Grey on the map means no data, never safe.</b> A district with no recent reports
              is unknown, not healthy.
            </li>
            <li>
              <b>Data ends in 2022</b> in the current EpiClim file. There is no live IDSP feed
              yet; new weeks arrive only through clinic reports and CSV imports.
            </li>
            <li>
              <b>The outbreak-probability model is honest about low skill:</b> pooled
              backtest 2018–2022 PR-AUC 0.0476, about 1 in 11 alerts real. Treat every alert
              as a prompt to investigate, not a prediction.
            </li>
            <li>
              <b>Duplicate reports exist</b> in EpiClim: 1,096 duplicate rows in 496 groups
              sharing (date, state, district, disease). Counts use the cleaned file, which
              keeps the first report per group.
            </li>
            <li>
              <b>HMIS data has no bed counts and no districts</b> (state-level service volumes,
              2010–11). It is not a bed source.
            </li>
            <li>
              <b>Thin states use a pooled forecast</b> across states, so they are no longer
              refused outright — but their forecasts are the least certain and are labelled
              as such.
            </li>
            <li>
              <b>Alerts are a rule, not a diagnosis:</b> a week fires an alert when cases exceed
              2× the prior 4-week average. A human officer confirms every alert.
            </li>
          </ul>
        </CardContent>
      </Card>

      <Card className="depth-card tilt-3d">
        <CardHeader>
          <CardTitle>Licences and credits</CardTitle>
        </CardHeader>
        <CardContent>
          <ul className="list-disc space-y-1 pl-5 text-sm text-ink-soft">
            <li>EpiClim dataset — Zenodo record 14580510 (see its record page for licence).</li>
            <li>District shapes — MIT licence (datta07/INDIAN-SHAPEFILES).</li>
            <li>Map rendering — MapLibre GL JS (BSD-3-Clause).</li>
            <li>
              Built by the IOMP team at CMR Technical Campus, Hyderabad — Vaishnavi, Sai Nithin,
              Rajesh; guide Dr. S. Rao Chintalapudi. TRL-5 prototype, not a replacement for
              IDSP–IHIP.
            </li>
          </ul>
        </CardContent>
      </Card>
    </div>
  )
}

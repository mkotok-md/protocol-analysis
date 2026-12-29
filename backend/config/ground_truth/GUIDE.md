# Ground truth labelling guide

The ground truth is the expected configuration of 20 public ELISA protocols, written by hand, so that extraction can be measured against it. No accepted value may come from a model. Files with `done: false` are drafts. For an independent review, label the PDF first, then compare your work with the draft. Resolve differences from the PDF before marking it done.

| File | Holds |
| --- | --- |
| `manifest.json` | Each protocol's title, authors, source, license, PDF checksum, `done` and accepted exceptions |
| `pdfs/<id>.pdf` | The PDF to label from. Committed, since all are CC BY 4.0 and `manifest.json` credits the authors |
| `configurations/<id>.json` | The values you write |
| `text/<id>.txt` | The PDF's text by page, for copying quotes. Not committed |

## Commands

Run these in `backend/`:

- `uv run config/manage.py check_ground_truth tnf` shows every problem in one protocol.
- `uv run config/manage.py check_ground_truth` checks everything and shows progress. CI runs the same check.
- `uv run config/manage.py new_ground_truth tnf` creates the text file again, for example after a fresh clone. It never overwrites anything, so delete the old text file first if you replaced a PDF.

When a protocol is finished, set `"done": true` in `manifest.json`. From then on its errors fail CI. Until then you can commit half-finished files.

To add or swap a protocol, save its PDF in `pdfs/` and run:

```bash
uv run config/manage.py new_ground_truth my-elisa --title "…" --authors "…" --url https://… --license "CC BY 4.0"
```

To remove one, delete its entry, PDF and configuration.

## The main rules

1. **Copy what the protocol says.** Keep numbers and units as written, subject to the timer and typography conventions below. Don't convert between units or calculate missing values.
2. **If it isn't stated, use `null`.** Don't fill in what is "usual", even if you're sure.
3. **Copy apparent mistakes too.** If the protocol says 100 mL per well, write 100 mL and add it to your notes.
4. **Every value needs a page and a quote.** Check that the quote supports the value in context.
5. **Don't look at any AI output for a protocol before you finish it.**

A few fields are yours to work out:
- `format` and `role` are categories. Choose them from how the assay works, even if the word isn't used, and quote the sentence that shows it best.
- `order` is your own count of the steps.
- `number_of_points` may be counted from the listed standards.

## Order of work

1. Label 3 different protocols first, for example `alpha-synuclein`, `indirect-abcam` and `spa-inhibition`.
2. Write down every case this guide doesn't answer, and settle it before doing the other 17.
3. After any rule change, go back and fix the finished files.
4. A few days after finishing, redo 4–5 protocols without looking at your first version, then compare. A field that often differs needs a clearer rule.

## Pages and quotes

- `source_page` is the page's position in the PDF, starting at 1.
- Copy quotes from `text/<id>.txt`, not from a PDF viewer. Keep them short, but include the value and its unit: `incubate for 1 h at 37 °C`.
- Put a quote on one line: replace line breaks with spaces, and write `"` inside it as `\"`.
- A quote must come from one page. If a sentence crosses pages, quote the part that holds the value.
- Don't quote across a step number, or from a heading into its step. The PDF text has the number between them, so the quote won't match.
- Upper or lower case, line breaks and extra spaces don't matter. The words do.
- Prefer the numbered steps, then the materials list, then the abstract. Avoid the "Keywords" line.
- If the value is only in an image, use `null` and note it. Extraction can't read images.
- Include enough context to identify the right sample, reagent, plate or procedure. A volume quoted only for standards cannot establish the sample volume. If the same phrase occurs twice on a page, extend it to distinguish the uses when they differ.
- For a combined action, quote the main operation and its object. When the timing or condition appears separately, use the duration or temperature quote to support it. If a separate instruction applies to many steps, record its scope and page in Notes.
- Keep qualifiers such as “typically”, “up to” and “at least” in the evidence. Never shorten a quote to turn an example into a requirement.

## Which values belong in the draft?

1. Identify the procedure and options being labelled. Follow the numbered procedure through to its readout. Use materials and general instructions to fill gaps only when they apply to that procedure.
2. Use specific working instructions, including an explicitly selected recommendation. Leave a field `null` when the only number is an example, a typical setting, a troubleshooting suggestion or a starting point for optimization. “Follow the kit instructions, typically …” leaves the value kit-dependent. Apply range and first-option rules only after this check.
3. Keep each quantity attached to its stated purpose. Exclude collection and preparation plates from the assay well count. For directly coated samples, use the sample volume only when it belongs to the selected sample. Keep a named coating reagent separate from a sample.
4. Use `standard_curve` for a series of standards or calibrators used to measure an unknown. A dilution series used only to measure binding activity or estimate EC50 does not qualify. Leave all three fields `null` in that case.
5. For a partial curve, keep each supported field. Count named nonzero standards once, excluding replicates, controls and blanks. Prefer explicit standard identifiers over an inconsistent list of concentrations and document the conflict. Never infer a factor from consecutive concentrations. An incomplete-curve warning can be correct.

## Fields

| Field | What to write |
| --- | --- |
| `assay.name` | The title as printed in the PDF. Some titles in `manifest.json` are shortened |
| `assay.format` | `direct`, `indirect`, `sandwich` or `competitive` (see below) |
| `assay.target` | What the assay detects or measures |
| `assay.sample_type` | The sample, as written: serum, plasma, urine. If there are several, copy the phrase |
| `plate.well_count` | A whole number, only if stated |
| `plate.volume_per_well` | The volume of **sample** added per well |
| `reagents[].role` | `coating`, `blocking`, `detection`, `substrate` or `stop`; otherwise `null` |
| `reagents[].name` | The name as written, without the supplier or catalogue number |
| `reagents[].concentration` | Working concentration, not stock |
| `reagents[].dilution` | The second number only: 1:5000 is `5000` |
| `steps[].order` | Your own count: 1, 2, 3… Quote the start of the step |
| `steps[].action` | A short phrase using the protocol's words |
| `steps[].duration`, `temperature` | As written, with the unit |
| `steps[].wash_cycles` | Number of washes. "4X" is `4` |
| `readout.wavelength` | The main reading wavelength |
| `readout.reference_wavelength` | The wavelength subtracted as background |
| `standard_curve.top_concentration` | The highest standard |
| `standard_curve.dilution_factor` | 2-fold is `2`. Don't work it out from a list of concentrations |
| `standard_curve.number_of_points` | As stated, or count the listed standards. Don't count the zero or blank |

**Choosing the format**
- **direct:** the antigen is on the plate, and the labelled binder attaches to it with nothing in between.
- **indirect:** the antigen is on the plate, an antibody binds it, and a labelled second binder detects that antibody.
- **sandwich:** the target is held between a capture binder on the plate and a detection binder.
- **competitive:** the sample competes for binding, so more target usually means less signal. If an assay is competitive and also something else, choose `competitive`.

**Choosing reagents**
- List what goes into the wells: coating, blocking, antibodies, conjugates, substrate and stop solution.
- Leave out wash buffers, diluents, samples and standards.
- A primary antibody, biotinylated antibody, streptavidin-HRP or labelled secondary is `detection`. List each one separately.
- A labelled competitor (tracer) has the role `null`.
- If the plate comes pre-coated, still add the coating reagent if it is named.

**Splitting steps**
- Start with the first operation on the assay plate and end with the readout. Leave out unpacking, buffer preparation, sample preparation and subsequent analysis.
- Keep independently numbered plate operations, including standalone blotting, equilibration and aspiration. Keep incidental handling with its parent action. Group the substeps of a single loading instruction that lists wells or replicates, unless they have distinct timings or a later instruction refers to one of them.
- Combine an addition and its immediate incubation, even across a numbering boundary. If a separate timed action intervenes, preserve the sequence. Give each independently timed action its own step. Never sum durations.
- Record one step per wash series. Consecutive cycles explicitly labelled `1/3`, `2/3`, `3/3` form one series with a count of three. Keep distinct instructions or changes of buffer separate. A single fill and aspiration without a stated count has `wash_cycles: null`.
- For a repeat, follow the **PDF's numbering**. Quote the repeat for its action and the referenced wash for its count. If the reference covers multiple distinct washes, repeat each in order. If it points to an unrelated step, preserve the literal reference, leave the count `null` and note the conflict. Never silently substitute a different step.
- Keep stopping and reading separate. Preserve “immediately”, deadlines, read windows and intervals in `action`. A deadline or interval alone gives no elapsed `duration`. If a read window appears in the previous instruction, quote it for the action and quote the read instruction for the order.

## Unclear cases

Use these conventions consistently. Record any unresolved choice in Notes.

| The protocol says | Write |
| --- | --- |
| "overnight" | Duration `null`; keep the word in `action` |
| "room temperature" or "RT" | Temperature `null`; keep the words in `action` |
| "overnight (16–18 h)" or "room temperature (18–25 °C)" | The lower number, as for any range |
| A range, such as 1–2 h | The lower number; quote the whole range |
| "at least 2 h" | `2` |
| A timed operation lasting “up to 60 min” | Keep “up to” in the action and use the stated upper bound. Distinguish this from a deadline for starting another action |
| “45 minutes ± 5 minutes” | Use the stated nominal value and quote the tolerance. Do not calculate limits |
| A timer such as `02:00:00` or `00:15:00` | For a single nonzero component, use its number and unit (hours, minutes or seconds). Quote the timer. For mixed components, retain the timer in the action and leave duration null |
| An apparent `oC` in place of `°C` | Use `°C` for this typographic variant and keep `oC` in the quote. A bare degree sign stays bare |
| Options, such as "1 h at 37 °C or overnight at 4 °C" | The first option |
| Two plate sizes or readouts | The first complete one, used for all fields |
| Several procedures in one PDF | The one the title describes. Note your choice |
| Several antigens or antibodies used the same way | The first one |
| An amount with no volume, such as 100 ng per well | Value `100`, unit `ng/well` |
| A unit the check rejects, such as a bare `ng` | The unit as written, with an exception for `unit.not_allowed` |
| A strength, such as 2 N acid or 3% milk | Concentration `2` with unit `N`, or `3` with unit `%` |

## When a rule check fails on a correct value

The rules require a format, a well count, at least one step and a wavelength. Some protocols don't state them all. **Keep `null` and add an exception** to the protocol's entry in `manifest.json`. Don't add a value to make the check pass.

```json
"exceptions": [
  { "rule": "required.well_count", "field": "plate.well_count", "reason": "The protocol doesn't state it" }
]
```

The same goes for a pre-coated sandwich kit that doesn't name its coating reagent: add an exception for `combination.sandwich_antibodies` on `reagents`, and don't invent a reagent.

`rule` and `field` are what the check prints. Pages and quotes can't have exceptions: a copied quote always matches. An exception that is no longer needed is reported too.

The check can't see a wrong value with a genuine quote, or a value you missed. Only a second look finds those.

## JSON format

Every key must stay, even when its value is `null`. To add a reagent or step, copy the blank one.

A filled-in value (made-up example):

```json
"dilution": { "value": 5000, "source_page": 2, "source_quote": "diluted 1:5000" }
```

A filled-in measurement also has a unit:

```json
"duration": { "value": 1.5, "unit": "h", "source_page": 2, "source_quote": "Incubate for 1.5 h" }
```

Measurements are `volume_per_well`, `concentration`, `duration`, `temperature`, both wavelengths and `top_concentration`. Write numbers without quotation marks. If there are no reagents to list, use `[]`.

For a whole file in this format, see `../configurations/tests/data/sample_elisa.json`. Use it for the JSON only: it is test data, and it puts washes and the stop solution inside other steps and has no reading step, so your labels should look different.

## Worked example

Part of a made-up protocol, all on page 1:

> Mouse Protein X indirect ELISA
> 1. Coat a 96-well plate with 100 µL/well of Protein X at 2 µg/mL overnight at 4 °C.
> 2. Wash 3 times with PBS-T.
> 3. Add 50 µL of diluted serum per well and incubate for 1-2 h at room temperature.
> 4. Wash 3 times with PBS-T.
> 5. Add HRP anti-mouse IgG diluted 1:5000 and incubate for 1 h at 37 °C.

The plate:

```json
"plate": {
  "well_count": { "value": 96, "source_page": 1, "source_quote": "96-well plate" },
  "volume_per_well": { "value": 50, "unit": "µL", "source_page": 1, "source_quote": "Add 50 µL of diluted serum per well" }
}
```

The reagent in step 5:

```json
{
  "role": { "value": "detection", "source_page": 1, "source_quote": "Add HRP anti-mouse IgG diluted 1:5000" },
  "name": { "value": "HRP anti-mouse IgG", "source_page": 1, "source_quote": "Add HRP anti-mouse IgG diluted 1:5000" },
  "concentration": null,
  "dilution": { "value": 5000, "source_page": 1, "source_quote": "diluted 1:5000" }
}
```

Steps 2 and 3:

```json
{
  "order": { "value": 2, "source_page": 1, "source_quote": "Wash 3 times with PBS-T" },
  "action": { "value": "Wash with PBS-T", "source_page": 1, "source_quote": "Wash 3 times with PBS-T" },
  "duration": null,
  "temperature": null,
  "wash_cycles": { "value": 3, "source_page": 1, "source_quote": "Wash 3 times with PBS-T" }
},
{
  "order": { "value": 3, "source_page": 1, "source_quote": "Add 50 µL of diluted serum" },
  "action": { "value": "Add diluted serum and incubate at room temperature", "source_page": 1, "source_quote": "Add 50 µL of diluted serum per well and incubate for 1-2 h at room temperature" },
  "duration": { "value": 1, "unit": "h", "source_page": 1, "source_quote": "incubate for 1-2 h at room temperature" },
  "temperature": null,
  "wash_cycles": null
}
```

| The protocol says | Label | Why |
| --- | --- | --- |
| 100 µL coating, 50 µL serum | `volume_per_well` is `50` | It means the sample volume |
| "1-2 h" | `1` | The lower number, quoting the whole range |
| "room temperature" | Temperature `null` | There is no number, so the words go in `action` |
| "overnight" in step 1 | Duration `null` | The same; the temperature is still `4` |
| "1:5000" | `5000` | The second number only |
| "diluted serum" | Not in `reagents` | Samples aren't listed there |

## Before you mark one as done

- [ ] Every value has a page and a quote, and the quote contains the value (or shows it, for the fields you work out)
- [ ] Nothing else was converted, calculated or guessed
- [ ] Each `null` was searched for in the whole PDF
- [ ] Every repeat resolves to the cited PDF step or has a note explaining the broken reference
- [ ] Examples and suggested settings have been distinguished from actual working instructions
- [ ] Separate timed operations, intervals and read windows have been accounted for
- [ ] Steps are numbered 1, 2, 3… with no repeats
- [ ] `check_ground_truth <id>` shows no errors
- [ ] Hard choices are in the notes below

## Notes

These are **AI-assisted drafts pending independent human review**. Claude produced the first drafts and Codex revised the labels and citations. The notes document choices for a reviewer to verify. A passing check alone does not qualify a file for `done`.

| id | Field | What was unclear | What the draft has |
| --- | --- | --- | --- |
| rbm3 | format, conjugate role | Never says competitive. The only binder added is labelled RBM3 | `competitive`, role `null` |
| rbm3 | timing | Page 3 gives two successive durations in one sentence | Separate the two timed actions. The standard list gives no explicit dilution factor |
| biolegend-sandwich | plate handling and washes | Pages 5–7 number each cycle separately | Keep the two standalone handling steps on p. 5. Group the explicitly numbered cycles of each series |
| biolegend-sandwich | conjugate dilution | Page 7 describes a usual range for an independently determined optimum | `null` |
| pk-biotherapeutic | curve | Page 5 describes a typical factor and a seven-point curve with a separately mentioned blank | Keep the stated seven points. Factor and top concentration are `null` |
| pk-biotherapeutic | temperature | Page 2 defines room temperature for all assay steps unless otherwise specified | Use that range for steps that refer to room temperature on p. 6 |
| covid-dogs-cats | format | Called indirect, but uses antigen on the plate and labelled antigen | `sandwich` |
| covid-dogs-cats | second wash | Steps 12–13 add wash solution once, with no count | `null` |
| tnf | format | Never says sandwich. The standard concentrations are only in an image | `sandwich`; top concentration and factor `null` |
| tnf | broken repeats | Steps 24 and 26 on p. 7 point to Step 10 on p. 4, which has no wash count | Preserve “Step 10” and leave both counts `null`. Step 21 is a different instruction |
| gm-csf | curve | Page 3 gives seven standard dilutions without concentrations or a factor | Keep seven points. Both missing fields stay `null` |
| spa-inhibition | target, conjugate role | Ab-2 is the sample, and labelled SpA competes with it | Target Ab-2, role `null` |
| spa-inhibition | coating concentration | 100 μg/ml is before mixing with 2.8 ml of buffer | `null` |
| spa-inhibition | stop solution | Listed in the materials, never used in a step | Left out |
| hapten-coated | whole file | Two procedures: antibody binding (1–25) and competitive (26–36) | Competitive, with coating from steps 1–16 |
| hapten-coated | volume | Says 100 ml per well, clearly meant as µl | `100` `ml`, as written |
| hapten-coated | reagents | Acid and APTES treat the plate before coating | Steps only, not reagents |
| covid-antigen | target, antibodies | Spike and NP are measured together | The first one, Spike |
| covid-antigen | scope | Page 6, Step 10 sets room temperature for all subsequent steps | Keep the wording for the subsequent incubations, with no numeric temperature |
| covid-antigen | detection step | Adding the antibodies has no step of its own; 60 min appears only under optimization | A step with duration `null` |
| covid-rbd | plate, volumes | Gives both 384 and 96 wells | 384 wells throughout |
| covid-rbd | target | Never says it measures antibodies against RBD | `null` |
| egfr | sample, volume | No sample: a dilution series of the antibody is tested | `null` for both; the antibody is `detection` |
| egfr | antibody concentration | A dilution series has no single working concentration | `null` |
| egfr | standard curve | Page 12 describes a dose-response curve for EC50 | All three calibration fields are `null` |
| protein-lg | sample, volume | Immunoglobulins or serum are coated directly | Purified immunoglobulins as the coating; sample `null` |
| indirect-abcam | coating reagent | The sample itself is coated | No coating reagent |
| indirect-abcam | antibody dilutions | Only examples to optimize from | `null` |
| hiv-egg-yolk, protein-lg | duration | "1.30 h" may mean 1 h 30 min | `1.3`, as written |
| hiv-human-serum | last wash | "rewashing steps", with no count | `null` |
| alpha-synuclein | last step | Development and reading are one step, "up to 60 min" | One step, 60 min |
| albuwell-m | standard points | Pages 4–5 identify tubes 1–6 but list five concentrations and give no explicit factor | Keep six points. Leave the factor `null` |
| albuwell-m | plate | The well count on p. 4 describes collection equipment | Assay well count stays `null` |
| precoated-sandwich | standard points | "8-point" seems to include the blank | `7` (S1–S7) |
| precoated-sandwich | top concentration and dilutions | Page 5 gives an example range. Page 6 defers to kit instructions and gives typical dilutions | All three values are `null` |
| avian-prolactin, biolegend-sandwich | duration | Times are written as `24:00:00` | The hours or minutes they stand for |
| s1c-peptide | "freeze" | One word after the first wash, with no details | No step |
| s1c-peptide | intervals | Pages 4–5 give intervals between cycles | Keep the intervals in the actions. Total duration is `null` |
| s1c-peptide | conjugate | 0.5 ug/ml may be before or after the 1:2000 dilution | Both, as written |
| indirect-abcam | coating duration | The step says "overnight"; another page says 12–24 hours | `12` `hours` |
| covid-antigen | BT solution role | An enhancer, neither an antibody nor a conjugate | `null` |
| covid-rbd | secondary, standard | IgG, IgA and IgM have different dilutions and standards | IgG, the first |
| avian-prolactin | wash after the tracer | Step 11 stops after "0.3 mL" | Wash count `null` |
| avian-prolactin | wavelength | The materials say 470 nm, the step 450 nm | `450` |
| hapten-coated | formaldehyde | The materials say 0.02 M, the step 0.2 M | `0.2` |
| hapten-coated | top concentration | Page 8 gives the free hapten range, p. 9 refers to standard concentration and p. 11 identifies the dilution curve | Retain the upper endpoint as the highest standard. No factor or count is stated |
| spa-inhibition | "Repeat step 5" | PDF steps 4, 5 and 6 on p. 3 are distinct. Only step 6 states a count | Keep them separate. Step 5 and its repeat both have a `null` count |
| several | `sample_type` | Whether to include the species | As written: some have it, some don't |
| indirect-abcam, hapten-coated | temperature unit | The PDF text has `oC` for °C | `°C` |

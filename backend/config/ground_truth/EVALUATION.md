# Evaluating extraction

`evaluate_extraction` drafts the 20 protocols, compares each draft with its label and saves a report in `results/`. Each report explains how it is scored.

**The labels are AI drafts that no person has checked.** Until all are `done`, a report shows agreement between models, not accuracy. Don't use it to choose a model or to claim a quality level.

## Plain parsing

Fields that regular expressions read as well as the model can leave the prompt. Compared with the unchecked labels, parsing (`extraction/parsing.py`) is right for:

| Field | Right, including null in both |
| --- | ---: |
| `steps.order` | all, since it is the place in the list |
| `readout.wavelength` | 18 of 20 |
| `readout.reference_wavelength` | 17 of 20 |
| `plate.well_count` | 16 of 20 |

Prompt v2 leaves out `steps.order`. The parsers weren't tuned on the protocols they miss, because that would only fit these 20. The app stays on v1 until the labels are checked.

## Why the other fields need the model

| Field | Why |
| --- | --- |
| `assay.name` | The title's place differs, and the page also holds site headings |
| `assay.format` | Seldom named. It follows from how the assay works |
| `assay.target`, `assay.sample_type` | Free text, with other proteins and samples mentioned nearby |
| `plate.well_count` | Parsing also finds strips, culture plates and plates that aren't used |
| `plate.volume_per_well` | Many volumes per protocol. Only the sample's counts |
| `reagents.*` | Which substance goes into the wells, in what role, and which dilution is the working one |
| `steps.action` | Steps must be split, merged and told apart from preparation |
| `steps.duration`, `steps.temperature`, `steps.wash_cycles` | Each must go with the right step. Some refer to an earlier step |
| `readout.wavelength` | Parsing can't choose between alternatives or two substrates |
| `readout.reference_wavelength` | Worded in many ways, and often beside other wavelengths |
| `standard_curve.*` | Often only implied by a list or a table |

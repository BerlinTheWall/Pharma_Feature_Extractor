# Structured fields from Health Canada product monographs

This dataset gives 23 fields extracted by a large language model from 1,433
Health Canada product monographs, collected from the Drug Product Database in
January 2026. There is one row per monograph.

**For research only.** The values were extracted automatically and contain
errors. They must not be used for clinical decisions. The monograph itself
remains the reference.

DOI: https://doi.org/10.5281/zenodo.24749807

## How the data was made

All fields were extracted with Llama 3.1 8B (temperature 0.1), run locally
with Ollama 0.40.18. Two versions of the pipeline were used
(https://github.com/BerlinTheWall/Pharma_Feature_Extractor):

- **Nine evaluated fields, improved version** [TAG PENDING]: indications,
  contraindications, serious warnings and precautions, adverse events, drug
  interactions, kidney and liver dose adjustment, and the pregnancy and
  breastfeeding recommendations. This version finds each section of the
  monograph (from the PDF bookmarks, or by searching the text) and gives the
  whole section to the model. Two cleaning steps follow: (1) the two example
  terms shown in the instructions to the model ("hereditary angioedema",
  "severe hepatic impairment") are removed when the section does not contain
  them; (2) when fewer than half of the terms of a list field are found in its
  section, the terms not found are removed.
- **14 other fields, original version** (tag `paper-original`): brand,
  company, dates, ingredients, dosage, pharmacokinetics, metabolism,
  elimination, pharmacodynamics and the pregnancy and breastfeeding summaries.
  These fields were not evaluated.

The quality of the nine fields was measured on 20 annotated monographs, and
the results are in the paper [CITATION PENDING]. Known errors that remain:

- the model sometimes adds terms that are not in the section, for example
  other drugs of the same class in the drug interactions; about 2.6% of the
  list terms that are left are not found in their section;
- the serious warnings and precautions hold the boxed warning when the
  monograph has one, and otherwise the whole Warnings and Precautions section,
  so they can be long;
- the "contraindicated" option of the four categorical fields is sometimes
  chosen when the monograph only asks for caution.

## Files

- `monograph_extractions_release.csv` (UTF-8) and `.xlsx`: the same table.

## Columns

| Column | Content |
|---|---|
| Monograph ID | Name of the source PDF file in lowercase, without the extension |
| Source PDF | Path of the PDF file in our corpus: therapeutic class / generic drug / file |
| Brand Name, Company | From the first page of the monograph |
| Generic Drug, Drug Class | From the organization of the corpus |
| Initial Authorization, Revision Date | Dates from the monograph |
| Ingredients, Dosage, Dosage Numbers, Dosage Metric | Medicinal ingredients and strengths |
| Indication of Use, Contraindications, Serious warning and precautions, Adverse Events, Drug Interactions | Lists of short terms separated by commas |
| Kidney Function Dose Adjustment, Liver Function Dose Adjustment | One of: use with caution, no dose adjustment required, dose adjustment recommended, contraindicated |
| Pregnancy Recommendation, Breastfeeding Recommendation | One of: contraindicated, not recommended, use with caution, considered safe (breastfeeding only), no information |
| Pharmacokinetics, Metabolism, Elimination, Pharmacodynamics | Short summaries |
| Pregnancy Summary, Breastfeeding Summary | Summaries of two to four sentences |
| DIN | Drug Identification Number of this product and strength, when it was verified |
| Monograph PDF (Health Canada) | Link to the monograph on pdf.hres.ca, when it was verified |
| DPD Product Page | Page of the product in the Drug Product Database, when the DIN was verified |
| Note | Warning for the rows that should not be used |

Values such as `section_not_found` or `no breastfeeding information found`
mean that the pipeline did not find the field; `none_found` means that the
section was found but no term was extracted from it.

## Links and DINs

The links were first matched automatically, and the match was not always right.
Therefore, we downloaded every linked PDF and compared it with our copy of the
monograph. A link is given only when the PDF is the same file, the same
monograph with a close text (it was revised after January 2026), or a
monograph whose first pages name the same brand and company. A DIN is given
only when, in addition, its strength and its company or brand in the Drug
Product Database match the monograph. 1,261 rows have a link and 1,229 have a
DIN; the others are empty. The scripts are in `paper/release` of the
repository (https://github.com/BerlinTheWall/Pharma_Feature_Extractor/tree/main/paper/release).

## Scanned monographs

Four monographs (LEVOFLOXACIN 500mg and RIVA-METOPROLOL-L 25mg, 50mg and
100mg) are scanned PDF files with almost no text. Most of their nine
improved fields are `section_not_found`, most of their 14 other fields were
not taken from the document, and these rows are marked in `Note`. One
other scanned monograph (DILTIAZEM HYDROCHLORIDE INJECTION 5mg/ml) could not
be read and is not in the table.

## How to cite

Katebpourshahidi, H. (2026). Structured fields extracted from 1,433 Health
Canada product monographs with a large language model (Version 1.0) [Data set].
Zenodo. https://doi.org/10.5281/zenodo.24749807

Please also cite the paper that describes the pipeline [CITATION PENDING].

## License

The data is released under the Creative Commons Attribution 4.0 International
license (CC BY 4.0, https://creativecommons.org/licenses/by/4.0/). You may
share and adapt it for any purpose, as long as you cite the paper and this
dataset. The product monographs themselves belong to their manufacturers and
are available from Health Canada; they are not included.

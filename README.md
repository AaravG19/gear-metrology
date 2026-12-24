# Gear metrology | Furnace rack position and helix deviation

Does the change in a gear tooth’s geometry after heat treatment depend on where the gear sits in the furnace? This Python pipeline joins inspection readings to heat-treatment records, pairs measurements before and after treatment, and compares rack positions within each load.

**All data and figures in this repository are synthetic.** The generator deliberately introduces a temperature gradient and a temperature-dependent response. The analysis tests whether the pipeline recovers that pattern. It cannot establish the cause of distortion in a production furnace.

![Simulated mean helix change in micrometers for each of ten rack slots. Both outer columns show larger increases than the three inner columns.](figures/rack.png)

*Mean change in helix deviation (µm) by rack slot. Each cell averages 12 gears, one per simulated load. Positive values indicate an increase in the recorded characteristic. No tolerance or rejection threshold is assumed.*

## Run the demo

Use Python 3.10 or newer. The pipeline and tests use only the standard library.

```sh
git clone https://github.com/AaravG19/gear-metrology.git
cd gear-metrology
python -B -m unittest -v
python -B gears.py --demo --out results
```

Open `results/report.html` locally in a browser. Each run needs a new output directory to avoid overwriting previous results. The script runs offline and uses seed 419 for the demo.

| Explore | What to look for |
| --- | --- |
| [Python pipeline](gears.py) | Input validation, matching, aggregation, statistics and HTML rendering |
| [Tests](test_gears.py) | Duplicate records, unmatched loads, incomplete pairs, unequal sampling and reproducibility |
| [Inspection data](demo/synthetic_metrology.csv) and [rack placements](demo/synthetic_erp.csv) | 4,320 readings and 120 gear placements |
| [Gear results](demo/gears.csv) | One mean change per gear |
| [Load results](demo/loads.csv) | One comparison per load, with zone counts and temperature differences |
| [Example HTML report](demo/report.html) | Download and open locally to see the formatted analysis |

## Why compare positions within a load?

Helix deviation describes how far the tooth trace departs from its intended path across the gear face. Measuring more sites on one gear gives more information about that gear. Treating every reading as an independent gear would overstate the sample size.

1. Match each inspection to one enterprise resource planning (ERP) placement using gear and load IDs.
2. Pair the same site before and after treatment. Average the 18 post-minus-pre differences per gear.
3. Within each load, subtract the mean change of six inner gears (columns 2–4) from that of four outer gears (columns 1 and 5). This cancels a shift shared by the whole load.
4. Give each load equal weight. Use a two-sided exact sign test on nonzero differences and calculate Pearson correlation for loads with complete temperature data.

## What the demo recovered

The outer gears averaged **2.03 µm more change** than the inner gears. The gap was positive in 11 of 12 loads (two-sided sign test, p = 0.00635). The test evaluates direction across independent loads, not the size or practical importance of the gap.

![Outer minus inner helix change by load in micrometers. Load L09 is the sole negative contrast.](figures/loads.png)

The temperature gap and helix gap were positively correlated across loads (r = 0.87). Load L09 illustrates why the aggregate pattern is insufficient to predict every cycle. Its outer gears had a higher average simulated temperature offset and a smaller increase in helix deviation.

![Temperature gap in degrees Celsius versus helix gap in micrometers. Each point is one simulated load.](figures/thermal.png)

To test uneven heating as a physical explanation, randomize comparable gears across slots, record independent local temperatures, and track fixture support and quench exposure. Compare matched measurements before subsequent grinding.

## Run with compatible local CSV files

The following command runs the input-file path using the included examples.

```sh
python -B gears.py --inputs demo/synthetic_erp.csv demo/synthetic_metrology.csv --out replay
```

| UTF-8 file | Required columns | Contract |
| --- | --- | --- |
| ERP | `gear_id,load_id,row,column` | One placement per gear, rows A/B, columns 1–5. Optional `temp_offset_c` in °C relative to a common reference. |
| Inspection | `gear_id,load_id,site,stage,helix_um` | Exactly one `pre` and one `post` reading per gear, load and site in micrometers. |

IDs are case-sensitive strings. Reserve the `SYN-` gear prefix for synthetic examples. The code uses that prefix to label the entire run. Other inputs are labeled unverified. Use a consistent flank, datum, characteristic and sign convention. Missing temperature values exclude the affected load from the correlation. Repeated treatment cycles on the same gear require a different model.

Keep proprietary inputs and results outside this repository. The PNG figures above are static illustrations of the bundled demo. New runs produce CSV files and an HTML report.

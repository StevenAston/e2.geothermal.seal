# Batch geochemical screening of CO₂-cured industrial wastes for a mineral seal between stacked enhanced geothermal reservoirs

Steven Aston ([ORCID 0009-0001-0772-9932](https://orcid.org/0009-0001-0772-9932))

Draft preprint, not peer reviewed. Version 0.1.0. Text and figures: CC-BY-4.0. Code: MIT.

## Abstract

A cooled enhanced geothermal system (EGS) reservoir could be reused by drilling a hotter level beneath it from the same pad, provided the two levels do not short-circuit. We ask whether a seal made from industrial waste solids cured with CO₂ is chemically plausible. This first stage uses PHREEQC batch calculations at 25 MPa to screen basic oxygen furnace (BOF) steel slag, Class C and Class F fly ash and Bayer red mud, with basalt, olivine and lime for comparison. The screening criterion was a net solid-volume gain of at least 10 % within two years at 150–222 °C, scored conservatively as the smaller of a kinetic-precipitation and an equilibrium-precipitation run. BOF slag and Class C fly ash met it. With uncalibrated dissolution rates their best gains were +73.5 % and +28.0 %. With rates scaled to laboratory olivine uptake, BOF slag gained about +56 % and Class C ash about +11 %; at a lower, basalt-fitted rate Class C ash fell just short (+9.3 to +9.7 %), and BOF slag was not run. Class F ash and red mud did not meet the criterion. In the batch heating tests, little carbonate precipitated from the separated fluid: filling one litre of pore would take at least 2,032 kg of water for the best waste (Class C ash), 10,999 kg for BOF slag and 1,812 kg even for lime. This low yield points towards reacting solids placed where the seal is wanted, although flow volumes, deposit location and effect on permeability were not modelled. BOF slag releases substantial Cr and V in the model and, in oxic water, hexavalent chromium. These are batch results with surrogate mineral phases and partly uncalibrated kinetics. They do not show that a seal forms, lowers permeability or lasts.

## 1. Introduction

In an EGS, heat is extracted by circulating water through stimulated fractures in hot, low-permeability rock. The rock cools with production. Drilling a second, deeper level from the same pad would reuse surface infrastructure, but a connection between the levels would let water bypass the hot rock. The concept studied here places reactive solids at the base of the depleted upper zone (level A) and cures them with CO₂, so that the growth in solid volume closes flow paths before the lower level (level B) is developed.

Carbonate precipitation has been used to seal fractures in the field by a microbial route at shallow, cool conditions (Phillips et al., 2016), which would not be expected to work at the temperatures considered here. Carbonation of basalt and olivine under CO₂ pressure has been measured in the laboratory (Rosenbauer et al., 2012; Garcia et al., 2010).

The study is staged, with a go or no-go gate after each stage. This preprint reports Stage 0, batch geochemistry, which asks:

1. Which reagents react with CO₂-charged water fast enough at 90–250 °C?
2. What net change in solid volume does each produce?
3. Does fluid from the cooled zone precipitate carbonate when heated to level B conditions?
4. Does hot fluid from level B deposit silica when cooled?
5. Which trace metals are mobilised?
6. How much CO₂ is mineralised per tonne of reagent?

Transport, permeability change and the location of precipitation belong to Stage 1 (a one-dimensional column across the A–B boundary) and are not addressed here.

## 2. Methods

### 2.1 Reference case

The reference case is loosely modelled on the Cape Station EGS development in Utah. It is not a model of that site.

| Quantity | Base value | Basis |
| --- | --- | --- |
| Depth of level A | 2.5 km (8,200 ft) | assumption |
| Offset from level A to level B | 250 m | assumption (study design) |
| Geothermal gradient | 70 °C/km | monitoring at Cape: 170 °C at about 2.1 km (Lawrence Berkeley National Laboratory, 2026) |
| Original temperature at A | 204 °C | reported resource temperature (Fervo Energy, 2026) |
| Temperature at B | 221.5 °C | derived |
| Cooled zone A | 104 °C | assumption |
| Pore pressure | 25 MPa | derived, about hydrostatic |
| Formation water | dilute Na–Cl | assumption; no site analysis used |
| Host rock | granitoid | Utah FORGE petrography (Jones et al., 2019), a neighbouring site |

### 2.2 Thermodynamic model

All chemistry was computed with PHREEQC (Parkhurst and Appelo, 2013) through IPhreeqc (Charlton and Parkhurst, 2011), using the Thermoddem database, version 1.10 (Blanc et al., 2012), with a versioned overlay that adds pressure corrections from ion molar volumes (Appelo et al., 2014) and Peng–Robinson constants and carbonate-species molar volumes for CO₂ (Neveu et al., 2017). Without such data, databases can treat CO₂ as an ideal gas and badly overstate its solubility at these pressures.

CO₂ solubility was compared with the model of Duan and Sun (2003). From 5 to 150 °C and 0.1 to 35 MPa the error was at most 10.4 %. The model underpredicts solubility at higher temperatures, by 12.8–16.7 % at 200 °C and 17.0–26.6 % at 250 °C ([validation report](../validation/t04.md)). The activity model is B-dot; runs with ionic strength above 1 mol/kg of water were flagged (24 red mud runs).

### 2.3 Kinetics

Primary minerals dissolve by a transition-state rate law with Arrhenius temperature dependence, with parameters mainly from Palandri and Kharaka (2004) and, for basaltic glass, Gislason and Oelkers (2003). Reactive surface area follows from particle diameter (10, 50 or 200 µm) and a roughness factor. Some phases without published rates use analogue minerals, which is an assumption.

Two treatments of secondary precipitation were run for every kinetic case:

- **Kinetic:** calcite, magnesite, quartz and chalcedony nucleate and grow at finite rates. Growth rate forms follow published work for magnesite (Saldi et al., 2009, 2012), quartz and chalcedony (Rimstidt and Barnes, 1980). The nucleation term is uncalibrated.
- **Equilibrium:** secondary phases precipitate as soon as they are saturated.

Neither is a bound on solid volume. The kinetic treatment can leave bulkier metastable phases, or lag far behind equilibrium where nucleation is slow. Dolomite was suppressed.

Kinetic runs of the main grid carry a floor of 10⁻⁶ mol/kg of water on the surface used to grow new calcite and magnesite, as do the calibrated cases of §3.2 except one, noted there. The floor was introduced late in the study, so the laboratory comparison, nucleation sensitivity and trace-metal sensitivities quoted below come from runs made without it. This is a numerical device: from 10⁻¹⁰ to 10⁻⁶ mol/kg it moved two-year volume gain by at most 0.027 percentage points. An earlier solver setting produced a false loss of precipitate in some runs; the corrected scheme integrates the new phases by backward Euler, and cases that still show clamp warnings are excluded from the screening.

### 2.4 Reagents

Each reagent is an assemblage of database minerals based on typical published compositions ([reagent documentation](../reagents.md)). Glassy and poorly characterised phases are represented by crystalline surrogates, so **results for the waste reagents are bounds, not predictions for any particular material**. In the BOF slag assemblage the calcium ferrite is represented by an iron hydrogarnet that reacts quickly, an upper bound on ferrite carbonation. Compositions draw on Chaurand et al. (2007), Yildirim and Prezzi (2011) and Proctor et al. (2000) for slag, Izquierdo and Querol (2012) and Chancey et al. (2010) for fly ash, and Gräfe et al. (2011) and Mayes et al. (2011) for red mud, with certified reference materials where noted in the registry. No supplier assay was used.

Trace Cr, V, Ni, As and Se are assigned to host minerals and released in proportion as the host dissolves. The baseline fluid is anoxic and rock-buffered; an oxic case represents air-saturated conditioning water.

### 2.5 Experiments

| ID | Design | Grid | Completed |
| --- | --- | --- | ---: |
| E0.1 | Equilibrium with excess CO₂ | 8 reagents (including host rock); 90–250 °C; 15, 25, 35 MPa; 0.5, 1, 2 kg solid per kg water | 504 of 504 |
| E0.2 | Kinetic time series to 10 years | 7 reagents; 104, 150, 204, 221.5 °C; 25 MPa; 10, 50, 200 µm; anoxic and oxic; both precipitation treatments; 1 kg solid per kg water | 335 of 336 |
| E0.3 | Equilibrate at T_A, separate the fluid, heat to T_B | T_A 90, 104, 120 °C; T_B 180, 204, 222 °C; 7 reagents | 63 of 63 |
| E0.4 | Equilibrate with host rock at T_B, cool to T_A | T_B 204, 222, 238 °C; T_A 90, 104, 120 °C | 9 of 9 |

Trace-metal release (E0.5) is read from the E0.2 runs. Net solid-volume change is expressed as a fraction of the initial reagent solid volume.

### 2.6 Screening criterion

Stage 0 passes if at least one waste reagent gains at least 10 % net solid volume within two years at some temperature from 150 to 222 °C at 25 MPa. For each case (reagent, temperature, particle size, redox) the peak gain within two years is found in both the kinetic and the equilibrium run, and **the smaller of the two is the score**. There are 18 such cases per waste.

The criterion was revised during the study, after early Stage 0 results had been seen. The original version also required carbonate precipitation in the heating step (E0.3) and did not pair the two precipitation treatments. The heating-step requirement was dropped when that deposit proved very small (§3.4), and the paired minimum was added to guard against both inflated and delayed volume gain. The revised thresholds were confirmed on 2026-12-06. They are a screening choice, not a derived sealing requirement.

## 3. Results

### 3.1 Screening outcome

With uncalibrated primary rates, BOF slag and Class C fly ash met the criterion in all 18 cases; Class F ash and red mud met it in none.

| Waste | Cases passing | Best score | Same case at exactly 2 years | Conditions of best case |
| --- | ---: | ---: | ---: | --- |
| BOF slag | 18 of 18 | +73.50 % | +73.50 % | 221.5 °C, anoxic, 10 µm |
| Class C fly ash | 18 of 18 | +27.95 % | +24.04 % | 150 °C, anoxic, 50 µm |
| Class F fly ash | 0 of 18 | +3.16 % | +3.16 % | 221.5 °C, oxic, 10 µm |
| Bayer red mud | 0 of 18 | −0.06 % | −10.90 % | 204 °C, anoxic, 200 µm |

![Equilibrium CO₂ uptake and two-year solid-volume change](../../reports/figures/stage0-carbonation.png)

*Figure 1. Top: equilibrium CO₂ mineralisation (E0.1) at 25 MPa and 1 kg reagent per kg water. Bottom: peak net solid-volume change within two years (E0.2) at 150–221.5 °C for both precipitation treatments, including cases not evaluable.*

![Solid-volume change over time](../../reports/figures/stage0-kinetics-timeseries.png)

*Figure 2. Net solid-volume change from 1 s to 10 years in the kinetic runs, with the two-year, 10 % screening mark.*

### 3.2 Effect of rate calibration

Uncalibrated rates overpredict laboratory uptake. For basalt the model gave 0.278 t CO₂ per tonne at 60 days (104 °C) against 7.5–7.6 wt% measured at 100 °C and 30 MPa (Rosenbauer et al., 2012). For olivine it gave 0.573 t/t at 14 days against 0.256–0.264 t/t at 150 °C and 15 MPa (Garcia et al., 2010) ([comparison](../validation/t010b.md)).

Scaling all primary dissolution rates by 0.027 fits the olivine uptake at 14 days. A refit to the basalt data gives 0.0111, a factor of 2.5 lower. The two rocks disagree, so 0.027 is used as the calibration and 0.0111 as a sensitivity. Results below are for 50 µm, anoxic cases.

| Waste | Rate multiplier | Score at 150 °C | Score at 204 °C | Outcome |
| --- | ---: | ---: | ---: | --- |
| BOF slag | 0.027 | +56.16 % | +56.26 % | pass |
| Class C fly ash | 0.027 | +10.84 % | +11.58 % | pass, narrowly |
| Class C fly ash | 0.0111 | +9.34 % | +9.70 % | fail, narrowly |
| BOF slag | 0.0111 | not run | not run | — |

The kinetic run behind the BOF slag score at 150 °C and multiplier 0.027 was made without the growth floor of §2.3; no seeded run was made for that case. The score shown (+56.16 %) is from the equilibrium run, which was the smaller of the pair (unseeded kinetic: +61.57 %).

The result for Class C ash therefore depends on a rate factor that the available data do not fix. For BOF slag the margin over the threshold is large at both rates tested, but it was not tested at the lower rate.

Nucleation parameters had a small effect on CO₂ uptake (at most 0.00233 t/t at two years over 32 perturbations, run before the growth floor was introduced) and on volume at 204 °C (at most 0.011 percentage points). At 150 °C, however, a 100-fold change in the prefactor moved volume gain by up to 9.59 percentage points (olivine; 4.51 for BOF slag) as silica phases swapped. That is larger than the margin by which Class C ash passes or fails.

### 3.3 CO₂ uptake and volume change

| Reagent | Maximum equilibrium uptake, t CO₂/t (25 MPa, 1:1) | Maximum equilibrium volume change | Best two-year score, any temperature |
| --- | ---: | ---: | ---: |
| BOF slag | 0.529 | +74.2 % | +73.5 % |
| Class C fly ash | 0.175 | +36.1 % | +28.5 % |
| Class F fly ash | 0.000 | +11.7 % | +3.2 % |
| Bayer red mud | 0.002 | −33.2 % | −0.1 % |
| Lime | 0.594 | +11.6 % | +11.6 % |
| Basalt | 0.316 | +46.5 % | +49.0 % |
| Olivine | 0.590 | +79.2 % | +79.0 % |
| Host granitoid | 0.043 | −3.0 % | not run |

The kinetic values in the last column use uncalibrated rates. Volume gain and CO₂ uptake do not track each other: lime takes up the most CO₂ but gains little volume, and Class F ash gains some volume in equilibrium with no measurable uptake.

### 3.4 Heating and cooling steps

Carbonate precipitated on heating was very small. Filling one litre of pore would need at best 1,812 kg of water (lime), 2,032 kg (Class C ash) or 10,999 kg (BOF slag). Class F ash and red mud deposited none. Cooling fluid equilibrated with the host rock precipitated silica in all nine cases, needing 7,670 to 14,100 kg of water per litre of pore.

![Precipitation on heating and cooling](../../reports/figures/stage0-thermal-steps.png)

*Figure 3. Precipitate volume per kilogram of water on heating (E0.3) and cooling (E0.4) of separated fluid.*

### 3.5 Trace metals

Without sorption or trace solubility phases, which makes these upper estimates for the assumed compositions, the highest dissolved concentrations were:

| Waste | Highest values, mol per kg of water |
| --- | --- |
| BOF slag, anoxic | Cr 2.4 × 10⁻², V 1.3 × 10⁻², Ni 6.4 × 10⁻⁴ |
| BOF slag, oxic | as above, with Cr(VI) 6.0 × 10⁻³ |
| Bayer red mud | V 2.4 × 10⁻², Ni 5.6 × 10⁻³, As 1.9 × 10⁻³ |
| Class F fly ash | V 9.4 × 10⁻³, As 3.0 × 10⁻³ |
| Class C fly ash | V 4.1 × 10⁻³, As 5.6 × 10⁻⁴ |

In oxic water without a sink, BOF slag reached 73–314 mg of Cr(VI) per kg of water in 11 of 12 cases. In anoxic water Cr(VI) stayed below 2 × 10⁻¹⁶ mol/kg. **Any use of BOF slag in this concept would need oxygen-free placement.**

Two sensitivities lower some values ([sorption](../validation/t010c.md), [solubility phases](../validation/t010g.md)):

- Sorption on newly formed hematite, using surface constants measured at 25 °C on hydrous ferric oxide (Dzombak and Morel, 1990), cut median peak As from BOF slag to about a tenth and V to about half, left Se unchanged, and moved volume gain by at most 0.89 percentage points. Capacity is an upper bound.
- Allowing eskolaite (Cr₂O₃) and V₂O₄ to precipitate held dissolved Cr near 6 × 10⁻⁶ mg/kg and V at 0.05 mg/kg by two years, after an early V peak of 440–487 mg/kg. These are lower estimates, and only BOF slag at 150 °C was run.

![Peak dissolved trace metals](../../reports/figures/stage0-trace-metals.png)

*Figure 4. Peak dissolved trace-metal concentrations in the E0.2 waste runs, without sorption sinks or trace solubility phases.*

## 4. Discussion

**Which reagents go forward.** BOF slag is the lead candidate. Class C fly ash is a secondary candidate whose result depends on the dissolution rate. Class F ash and red mud did not work on their own; mixtures were not tested.

**Where the seal would come from.** The low yield in the heating step (§3.4) counts against a seal built mainly from cations dissolved in the cooled zone and carried into hotter rock. It does not rule one out: the calculations give deposit per kilogram of water, not the cumulative flow available, where the deposit would form or how much is needed to restrict permeability. Stage 1 therefore pursues reaction of solids placed at the seal location. Stage 1 assumes the solids are already in place, as a prescribed loading profile, and tests under that assumption whether the inlet clogs before the layer reacts and whether the precipitate lowers permeability. Whether such solids can physically be placed in fractures remains open: Stage 1 does not model slurry transport or settling.

**Limits of the comparison with experiments.** The basalt and olivine controls carbonate as expected in direction and order of magnitude, but only after rate scaling do they approach measured uptake, and one factor does not fit both. No experiment on the waste reagents at these conditions was used for calibration.

**Environmental constraint.** The Cr and V concentrations in the no-sink calculations are high enough that containment, fluid monitoring and regulatory acceptability would need to be addressed before any field use. This study does not assess them.

## 5. Limitations

- Batch calculations assume perfect mixing. There is no transport, permeability, mechanics or thermal stress.
- Waste compositions are typical published values, and glassy phases are crystalline surrogates.
- Nucleation parameters and several analogue rate laws are uncalibrated.
- The main grid uses uncalibrated primary rates; calibrated cases cover only 50 µm anoxic conditions at 150 and 204 °C.
- CO₂ solubility is underpredicted at 200 °C and above.
- The water chemistry, cooled-zone temperature, depth and level offset are assumptions. The host rock mineralogy is from a neighbouring site, and its As and Se contents are assumed.
- Smectite and calcium silicate hydrate molar volumes and some trace-element contents are assumed.
- Of 336 kinetic runs, one failed (basalt, exceeded the 7,200 s time limit), leaving one basalt case unevaluated. One lime case is not evaluable because of a solver clamp warning. Neither affects a waste reagent.

## 6. Conclusions

At the batch level, a CO₂-cured seal made from industrial waste is not ruled out. BOF steel slag gains well over the 10 % screening threshold at every rate tested, and Class C fly ash passes or narrowly fails depending on the rate calibration. Carbonate transported in solution gave a low yield in the batch heating tests (at least 2,032 kg of water per litre of pore filled for any waste reagent), so it is not the route pursued. BOF slag's chromium release requires oxygen-free placement and further assessment. The study proceeds to Stage 1, a one-dimensional column model, to test whether the reaction closes a flow path where it is wanted.

## Code and data availability

Code, parameter registry, scenarios, reports and run index: <https://github.com/StevenAston/e2.geothermal.seal>. The main grid ran from commit `b02bad3` with `phreeqcrm` 0.0.20. Every main-grid run has a hashed run key covering its inputs, database and solver version ([run index](../../reports/stage0-run-index.csv)). A reproduction check reran a sample of cached validation runs with byte-identical results ([report](../validation/t010e-repro.md)). Physical, chemical and reagent parameters are held in `data/registry/` with their sources, and the full parameter table is in the [Stage 0 report](../../reports/stage0.md).

## References

- Appelo, C. A. J., Parkhurst, D. L. and Post, V. E. A. (2014). Equations for calculating hydrogeochemical reactions of minerals and gases such as CO₂ at high pressures and temperatures. *Geochimica et Cosmochimica Acta* 125, 49–67. <https://doi.org/10.1016/j.gca.2013.10.003>
- Blanc, P., Lassin, A., Piantone, P., Azaroual, M., Jacquemet, N., Fabbri, A. and Gaucher, E. C. (2012). Thermoddem: A geochemical database focused on low temperature water/rock interactions and waste materials. *Applied Geochemistry* 27, 2107–2116. <https://doi.org/10.1016/j.apgeochem.2012.06.002>
- Chancey, R. T., Stutzman, P., Juenger, M. C. G. and Fowler, D. W. (2010). Comprehensive phase characterization of crystalline and amorphous phases of a Class F fly ash. *Cement and Concrete Research* 40, 146–156. <https://doi.org/10.1016/j.cemconres.2009.08.029>
- Charlton, S. R. and Parkhurst, D. L. (2011). Modules based on the geochemical model PHREEQC for use in scripting and programming languages. *Computers & Geosciences* 37, 1653–1663. <https://doi.org/10.1016/j.cageo.2011.02.005>
- Chaurand, P., Rose, J., Briois, V., Olivi, L., Hazemann, J.-L., Proux, O., Domas, J. and Bottero, J.-Y. (2007). Environmental impacts of steel slag reused in road construction: A crystallographic and molecular (XANES) approach. *Journal of Hazardous Materials* 139, 537–542. <https://doi.org/10.1016/j.jhazmat.2006.02.060>
- Duan, Z. and Sun, R. (2003). An improved model calculating CO₂ solubility in pure water and aqueous NaCl solutions from 273 to 533 K and from 0 to 2000 bar. *Chemical Geology* 193, 257–271. <https://doi.org/10.1016/S0009-2541(02)00263-2>
- Dzombak, D. A. and Morel, F. M. M. (1990). Surface Complexation Modeling: Hydrous Ferric Oxide. John Wiley & Sons. <https://www.resolutionmineeis.us/sites/default/files/references/dzombeck-morel-1990.pdf>
- Fervo Energy (2026). Fervo Energy learning curve continues on 3rd generation well design, boosting drilling rates by 143% since its first Cape Station well. <https://www.barchart.com/story/news/3193818/fervo-energy-learning-curve-continues-on-3rd-generation-well-design-boosting-drilling-rates-by-143-since-its-first-cape-station-well>
- Garcia, B., Beaumont, V., Perfetti, E., Rouchon, V., Blanchet, D., Oger, P., Dromart, G., Huc, A.-Y. and Haeseler, F. (2010). Experiments and geochemical modelling of CO₂ sequestration by olivine: Potential, quantification. *Applied Geochemistry* 25, 1383–1396. <https://doi.org/10.1016/j.apgeochem.2010.06.009>
- Gislason, S. R. and Oelkers, E. H. (2003). Mechanism, rates, and consequences of basaltic glass dissolution: II. An experimental study of the dissolution rates of basaltic glass as a function of pH and temperature. *Geochimica et Cosmochimica Acta* 67, 3817–3832. <https://doi.org/10.1016/S0016-7037(03)00176-5>
- Gräfe, M., Power, G. and Klauber, C. (2011). Bauxite residue issues: III. Alkalinity and associated chemistry. *Hydrometallurgy* 108, 60–79. <https://doi.org/10.1016/j.hydromet.2011.02.003>
- Izquierdo, M. and Querol, X. (2012). Leaching behaviour of elements from coal combustion fly ash: An overview. *International Journal of Coal Geology* 94, 54–66. <https://doi.org/10.1016/j.coal.2011.10.006>
- Jones, C. G., Moore, J. N. and Simmons, S. F. (2019). Petrography of the Utah FORGE site and environs, Beaver County, Utah. Utah Geological Survey Miscellaneous Publication 169-K. <https://doi.org/10.34191/MP-169-K>
- Lawrence Berkeley National Laboratory (2026). Scientists develop new technology to continuously monitor geothermal energy operations. <https://newscenter.lbl.gov/?p=57528>
- Mayes, W. M., Jarvis, A. P., Burke, I. T., Walton, M., Feigl, V., Klebercz, O. and Gruiz, K. (2011). Dispersal and attenuation of trace contaminants downstream of the Ajka bauxite residue (red mud) depository failure, Hungary. *Environmental Science & Technology* 45, 5147–5155. <https://doi.org/10.1021/es200850y>
- Neveu, M., Desch, S. J. and Castillo-Rogez, J. C. (2017). Aqueous geochemistry in icy world interiors: Equilibrium fluid, rock, and gas compositions, and fate of antifreezes and radionuclides. *Geochimica et Cosmochimica Acta* 212, 324–371. <https://doi.org/10.1016/j.gca.2017.06.023>
- Palandri, J. L. and Kharaka, Y. K. (2004). A compilation of rate parameters of water-mineral interaction kinetics for application to geochemical modeling. U.S. Geological Survey Open-File Report 2004-1068, U.S. Geological Survey. <https://doi.org/10.3133/ofr20041068>
- Parkhurst, D. L. and Appelo, C. A. J. (2013). Description of input and examples for PHREEQC version 3—A computer program for speciation, batch-reaction, one-dimensional transport, and inverse geochemical calculations. U.S. Geological Survey Techniques and Methods book 6, chap. A43, U.S. Geological Survey. <https://pubs.usgs.gov/tm/06/a43/>
- Phillips, A. J., Cunningham, A. B., Gerlach, R., Hiebert, R., Hwang, C., Lomans, B. P., Westrich, J., Mantilla, C., Kirksey, J., Esposito, R. and Spangler, L. (2016). Fracture sealing with microbially induced calcium carbonate precipitation: A field study. *Environmental Science & Technology* 50, 4111–4117. <https://doi.org/10.1021/acs.est.5b05559>
- Proctor, D. M., Fehling, K. A., Shay, E. C., Wittenborn, J. L., Green, J. J., Avent, C., Bigham, R. D., Connolly, M., Lee, B., Shepker, T. O. and Zak, M. A. (2000). Physical and chemical characteristics of blast furnace, basic oxygen furnace, and electric arc furnace steel industry slags. *Environmental Science & Technology* 34, 1576–1582. <https://doi.org/10.1021/es9906002>
- Rimstidt, J. D. and Barnes, H. L. (1980). The kinetics of silica-water reactions. *Geochimica et Cosmochimica Acta* 44, 1683–1699. <https://doi.org/10.1016/0016-7037(80)90220-3>
- Rosenbauer, R. J., Thomas, B., Bischoff, J. L. and Palandri, J. (2012). Carbon sequestration via reaction with basaltic rocks: Geochemical modeling and experimental results. *Geochimica et Cosmochimica Acta* 89, 116–133. <https://doi.org/10.1016/j.gca.2012.04.042>
- Saldi, G. D., Jordan, G., Schott, J. and Oelkers, E. H. (2009). Magnesite growth rates as a function of temperature and saturation state. *Geochimica et Cosmochimica Acta* 73, 5646–5657. <https://doi.org/10.1016/j.gca.2009.06.035>
- Saldi, G. D., Schott, J., Pokrovsky, O. S., Gautier, Q. and Oelkers, E. H. (2012). An experimental study of magnesite precipitation rates at neutral to alkaline conditions and 100–200 °C as a function of pH, aqueous solution composition and chemical affinity. *Geochimica et Cosmochimica Acta* 83, 93–109. <https://doi.org/10.1016/j.gca.2011.12.005>
- Yildirim, I. Z. and Prezzi, M. (2011). Chemical, mineralogical, and morphological properties of steel slag. *Advances in Civil Engineering* 2011. <https://doi.org/10.1155/2011/463638>

## Appendix: source of the headline numbers

| Numbers | Source in the repository |
| --- | --- |
| Run counts, commit | [Stage 0 report](../../reports/stage0.md) §1 |
| Screening outcome, calibrated scores | Stage 0 report §2.1 and §2.2 |
| Laboratory comparison, nucleation sensitivity | [t010b](../validation/t010b.md); Stage 0 report §3 |
| Rate calibration and growth floor | [t010g](../validation/t010g.md), [t010h](../validation/t010h.md) |
| CO₂ uptake and volume change | Stage 0 report §4 |
| Heating and cooling steps | Stage 0 report §5 |
| Trace metals and sensitivities | Stage 0 report §3 and §6; [t010c](../validation/t010c.md), [t010g](../validation/t010g.md) |
| CO₂ solubility error | [t04](../validation/t04.md) |
| Reference case and assumptions | [SPEC.md](../../SPEC.md) §4 and §11 |
| Physical and chemical parameters | Stage 0 report, parameter provenance table; `data/registry/` |

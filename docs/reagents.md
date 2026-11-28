# Reagent Library and Surrogate Documentation

**Task:** T0.5 (`SPEC.md` §6.4, §11 Q3, §11 Q5) · **Database:** `PHREEQC_ThermoddemV1.10_15Dec2020.dat` + `thermoddem_hp_co2_overlay.dat` ([ADR 0002](adr/0002-thermodynamic-database.md))

This document describes the eight mineralogical and industrial-waste reagent specifications stored in [data/reagents/](../data/reagents/), explains every phase surrogate mapping into `PHREEQC_ThermoddemV1.10_15Dec2020.dat`, documents congruent trace-element host assignments (`Cr`, `V`, `Ni`, `As`, `Se`), and records complete parameter provenance. All values in YAML files use strict SI units (`kg/m^3`, `1`, `kg/mol`, `m^3/mol`, `kg/kg`).

---

## 1. Reagent Assemblage Overview

| Reagent ID | Role | Density (`kg/m^3`) | Constituents (Thermoddem `db_phase`, mass fraction) | Primary Sources |
| --- | --- | ---: | --- | --- |
| `basalt` | `control` | 2,950 | `Anorthite` (0.20), `Albite(low)` (0.13), `Diopside` (0.20 crystalline + 0.20 glass surrogate), `Hedenbergite` (0.08), `Forsterite` (0.11), `Fayalite` (0.03), `Magnetite` (0.05) | `gudbrandsson2011`, `gislason2003`, `usgs_bhvo2` |
| `olivine` | `control` | 3,310 | `Forsterite` (0.822), `Fayalite` (0.132), `Enstatite(alpha)` (0.036), `Magnetite` (0.010) | `hangx2009`, `usgs_dts2b` |
| `bof_slag` | `waste` | 3,400 | `Larnite(beta)` (0.28), `Wustite` (0.25), `Akermanite` (0.15), `C3FH6` (0.12), `Wollastonite` (0.08), `Lime` (0.06), `Periclase` (0.06) | `chaurand2007`, `yildirim2011`, `proctor2000` |
| `bayer_red_mud` | `waste` | 3,050 | `Hematite` (0.35), `Goethite` (0.20), `Nepheline` (0.17), `Boehmite` (0.12), `Calcite` (0.07), `Gibbsite` (0.06), `Na2O` (0.03) | `grafe2011`, `mayes2011` |
| `fly_ash_f` | `waste` | 2,300 | `Amorphous_silica` (0.42), `Sillimanite` (0.23), `Mullite` (0.22), `Quartz(alpha)` (0.08), `Hematite` (0.05) | `chancey2010`, `nist_srm1633b` |
| `fly_ash_c` | `waste` | 2,600 | `Gehlenite` (0.35), `Amorphous_silica` (0.22), `Mullite` (0.12), `Sillimanite` (0.10), `Quartz(alpha)` (0.08), `Lime` (0.08), `Hematite` (0.05) | `nist_srm2691`, `izquierdo2012` |
| `lime` | `additive` | 2,240 | `Portlandite` (1.000) | `robie1995` |
| `host_granitoid` | `host_rock` | 2,670 | `Quartz(alpha)` (0.300), `Microcline` (0.260), `Albite(low)` (0.247), `Anorthite` (0.113), `Phlogopite` (0.040), `Annite` (0.040) | `jones2019_forge`, `usgs_gsp2` |

---

## 2. Documented Surrogate Mappings (`SPEC.md` §6.4 & §11 Q3)

Where `PHREEQC_ThermoddemV1.10_15Dec2020.dat` lacks a glassy, solid-solution, or waste-specific crystal phase, each reagent defines an explicit surrogate (`is_surrogate: true`) with documented stoichiometry and bounding behaviour. As required by `SPEC.md` §6.4, Stage 0 results involving industrial-waste surrogates are interpreted and reported as bounds rather than exact kinetic assays.

### 2.1 Solid-Solution End-Member Decompositions

- **`basalt` labradorite plagioclase (`An60`) -> `Anorthite` + `Albite(low)`:** Split `0.20 : 0.13` by mass (`~60:40` molar Ca:Na) to preserve bulk calcic plagioclase stoichiometry.
- **`basalt` augite clinopyroxene -> `Diopside` + `Hedenbergite`:** Split `0.20 : 0.08` by mass to capture both Ca–Mg carbonate alkalinity and Fe(II) supply for siderite/redox buffering.
- **`host_granitoid` plagioclase (`An30`) -> `Albite(low)` + `Anorthite`:** Split `0.247 : 0.113` by mass to reproduce an exact `70:30` molar Na:Ca (`An30.0`) oligoclase–andesine composition (`SPEC.md` §4).
- **`host_granitoid` biotite -> `Phlogopite` + `Annite`:** Split `0.040 : 0.040` by mass so Fe(II) dissolution from `Annite` sets the baseline rock-buffered anoxic redox state (`SPEC.md` §6.4).

### 2.2 Glass and Industrial Waste Phase Surrogates

- **`basalt` `basaltic_glass` -> `Diopside`:** Thermoddem V1.10 omits volcanic glass. Stoichiometric `Diopside` (`CaMgSi2O6`) provides `4.62 mol Ca + 4.62 mol Mg` (`9.24 mol` divalent carbonate-forming cations per kg) comparable to Stapafell basaltic glass (`~5.5 mol/kg` `Ca+Mg+Fe`) while releasing `Si` cleanly without spurious clay phases. In kinetic runs (T0.6), this phase is paired with the Gislason & Oelkers (2003) basaltic glass dissolution rate law rather than crystalline pyroxene rates.
- **`bof_slag` `srebrodolskite` -> `C3FH6` (`Ca3Fe2(OH)12`):** Anhydrous dicalcium ferrite / brownmillerite (`Ca2Fe2O5` / `Ca2(Al,Fe)2O5`) is absent from Thermoddem V1.10. Fe-hydrogarnet `C3FH6` supplies matching Ca and Fe(III) speciation (`6.88 mol Ca/kg` and `4.59 mol Fe/kg` vs `7.36 mol Ca/kg` and `7.36 mol Fe/kg` in pure `Ca2Fe2O5`) without introducing extra Mg or Si; because hydrogarnet is strongly undersaturated in CO₂-charged brine, this behaves as a fast-reacting upper bound on ferrite carbonation.
- **`bof_slag` `slag_glass` -> `Akermanite` (`Ca2MgSi2O7`):** Captures the rapidly cooled melilite–glass matrix hosting Ca and Mg silicates alongside crystalline larnite and wollastonite.
- **`bayer_red_mud` `desilication_product` -> `Nepheline` (`NaAlSiO4`):** Sodalite and cancrinite (`Na8Al6Si6O24(CO3,OH)2`) are absent from Thermoddem V1.10; `Nepheline` preserves the exact `1:1:1` `Na:Al:Si` feldspathoid framework stoichiometry of the Bayer desilication cage.
- **`bayer_red_mud` `residual_naoh` -> `Na2O`:** Solid `NaOH` is absent from standard aqueous databases; `Na2O` dissolves via `Na2O + 2 H+ = 2 Na+ + H2O`, donating identical caustic alkalinity (`2 mol OH-` per `mol Na2O`) upon fluid contact.
- **`fly_ash_f` aluminosilicate glass -> `Amorphous_silica` + `Sillimanite`:** Splitting `65 wt%` Class F pozzolanic glass into `0.42` `Amorphous_silica` (`SiO2`) and `0.23` `Sillimanite` (`Al2SiO5`) matches typical low-calcium glass bulk `SiO2/Al2O3` oxide proportions while separating glassy silica reactivity from crystalline `Mullite` (`0.22`) and `Quartz(alpha)` (`0.08`).
- **`fly_ash_c` high-Ca glass -> `Gehlenite` + `Amorphous_silica` + `Sillimanite`:** Class C sub-bituminous coal ash contains depolymerized calcium-aluminosilicate glass domains alongside siliceous glass. `Gehlenite` (`Ca2Al2SiO7`, `40.9 wt% CaO`) acts as a reactive Ca–Al–Si surrogate alongside `Amorphous_silica` (`0.22`), `Sillimanite` (`0.10`), and free `Lime` (`0.08`).
- **`olivine` `spinel_oxide` -> `Magnetite` (`Fe3O4`):** Mapping the `1.0 wt%` accessory oxide to `Magnetite` instead of stoichiometric `Chromite` (`FeCr2O4`) prevents double-counting aqueous Cr beyond the certified USGS `DTS-2b` bulk assay (`1,550 mg/kg`) when congruent trace-metal release is evaluated in Stage 0 metrics.

---

## 3. Trace-Element Hosts and Assumptions (`Cr`, `V`, `Ni`, `As`, `Se`)

Each reagent assigns all five tracked trace elements (`Cr`, `V`, `Ni`, `As`, `Se`) in `kg/kg` bulk reagent mass to an explicit primary host phase (`trace_elements[].host_phase`) so trace-metal release scales congruently with host-phase dissolution fraction:

- **Substantiated assays (`kind: sourced`):** `basalt` (`usgs_bhvo2` for Cr, V, Ni), `olivine` (`usgs_dts2b` for Cr, V, Ni), `bof_slag` (`proctor2000` / `chaurand2007` for Cr, V), `bayer_red_mud` (`mayes2011` for Cr, V, Ni, As), `fly_ash_f` (`nist_srm1633b` certified Cr, V, Ni, As, Se), `fly_ash_c` (`nist_srm2691` information values Cr, Ni, As), and `host_granitoid` (`usgs_gsp2` for Cr, V, Ni).
- **Assumed baselines (`kind: assumption`, `SPEC.md` §11 Q5):** Ultra-trace `As` and `Se` values omitted from USGS certificates (`BHVO-2`, `DTS-2b`, `GSP-2`) or `NIST SRM 2691` (`V`, `Se`), along with low-ppm bounds for `bof_slag` (`Ni`, `As`, `Se`), `bayer_red_mud` (`Se`), and `lime` (pure commercial limestone hydrated lime), carry explicit `assumption` provenance pending supplier assays.

---

## 4. Complete Reagent Provenance Table

| Field ID | Value (SI) | Unit | Kind | Source | Notes |
| --- | ---: | --- | --- | --- | --- |
| `basalt.density` | 2950 | kg/m^3 | sourced | Gudbrandsson et al. (2011), Materials description: crystalline basalt bulk density (~2950 kg/m^3) | Representative dense tholeiitic basalt grain density. |
| `basalt.phases.plagioclase_anorthite.mass_fraction` | 0.2 | 1 | derived | Gudbrandsson et al. (2011), Modal assemblage (~41-44% plagioclase, Ca end-member for An60) | CaAl2Si2O8 end-member of calcic plagioclase (~An60). |
| `basalt.phases.plagioclase_anorthite.molar_mass` | 0.278203 | kg/mol | derived | Blanc et al. (2012), Thermoddem V1.10 phase stoichiometry Ca(Al2Si2)O8 | — |
| `basalt.phases.plagioclase_anorthite.molar_volume` | 0.00010079 | m^3/mol | sourced | Robie & Hemingway (1995), Table 1, anorthite standard molar volume (100.79 cm^3/mol) | — |
| `basalt.phases.plagioclase_albite.mass_fraction` | 0.13 | 1 | derived | Gudbrandsson et al. (2011), Modal assemblage (~41-44% plagioclase, Na end-member for An60) | NaAlSi3O8 end-member of calcic plagioclase (~An60). |
| `basalt.phases.plagioclase_albite.molar_mass` | 0.262218 | kg/mol | derived | Blanc et al. (2012), Thermoddem V1.10 phase stoichiometry NaAlSi3O8 | — |
| `basalt.phases.plagioclase_albite.molar_volume` | 0.00010007 | m^3/mol | sourced | Robie & Hemingway (1995), Table 1, low albite standard molar volume (100.07 cm^3/mol) | — |
| `basalt.phases.clinopyroxene_diopside.mass_fraction` | 0.2 | 1 | derived | Gudbrandsson et al. (2011), Modal assemblage (~39% augite, Ca-Mg pyroxene component) | CaMg(SiO3)2 component of tholeiitic augite. |
| `basalt.phases.clinopyroxene_diopside.molar_mass` | 0.216547 | kg/mol | derived | Blanc et al. (2012), Thermoddem V1.10 phase stoichiometry CaMg(SiO3)2 | — |
| `basalt.phases.clinopyroxene_diopside.molar_volume` | 6.609e-05 | m^3/mol | sourced | Robie & Hemingway (1995), Table 1, diopside standard molar volume (66.09 cm^3/mol) | — |
| `basalt.phases.clinopyroxene_hedenbergite.mass_fraction` | 0.08 | 1 | derived | Gudbrandsson et al. (2011), Modal assemblage (~39% augite, Ca-Fe pyroxene component) | CaFe(SiO3)2 component supplying Fe(II) for siderite/redox buffering. |
| `basalt.phases.clinopyroxene_hedenbergite.molar_mass` | 0.248087 | kg/mol | derived | Blanc et al. (2012), Thermoddem V1.10 phase stoichiometry CaFe(SiO3)2 | — |
| `basalt.phases.clinopyroxene_hedenbergite.molar_volume` | 6.788e-05 | m^3/mol | sourced | Robie & Hemingway (1995), Table 1, hedenbergite standard molar volume (67.88 cm^3/mol) | — |
| `basalt.phases.olivine_forsterite.mass_fraction` | 0.11 | 1 | derived | Gudbrandsson et al. (2011), Modal assemblage (~17% Fo85-90 olivine, Mg end-member) | — |
| `basalt.phases.olivine_forsterite.molar_mass` | 0.140691 | kg/mol | derived | Blanc et al. (2012), Thermoddem V1.10 phase stoichiometry Mg2SiO4 | — |
| `basalt.phases.olivine_forsterite.molar_volume` | 4.365e-05 | m^3/mol | sourced | Robie & Hemingway (1995), Table 1, forsterite standard molar volume (43.65 cm^3/mol) | — |
| `basalt.phases.olivine_fayalite.mass_fraction` | 0.03 | 1 | derived | Gudbrandsson et al. (2011), Modal assemblage (~17% Fo85-90 olivine, Fe end-member) | — |
| `basalt.phases.olivine_fayalite.molar_mass` | 0.203771 | kg/mol | derived | Blanc et al. (2012), Thermoddem V1.10 phase stoichiometry Fe2SiO4 | — |
| `basalt.phases.olivine_fayalite.molar_volume` | 4.628e-05 | m^3/mol | sourced | Robie & Hemingway (1995), Table 1, fayalite standard molar volume (46.28 cm^3/mol) | — |
| `basalt.phases.basaltic_glass.mass_fraction` | 0.2 | 1 | assumption | — | 20 wt% interstitial basaltic glass typical of CarbFix tholeiitic flood/pillow basalt; crystalline balance adjusted accordingly. |
| `basalt.phases.basaltic_glass.molar_mass` | 0.216547 | kg/mol | derived | Gislason & Oelkers (2003), Stapafell basaltic glass Ca-Mg-Si divalent-cation proxy | Diopside stoichiometry provides ~9.24 mol divalent Ca+Mg per kg for carbonation bounding. |
| `basalt.phases.basaltic_glass.molar_volume` | 6.609e-05 | m^3/mol | sourced | Robie & Hemingway (1995), Table 1, diopside molar volume proxy (66.09 cm^3/mol) | — |
| `basalt.phases.magnetite.mass_fraction` | 0.05 | 1 | assumption | — | 5 wt% accessory Fe-oxide representative of tholeiitic basalts. |
| `basalt.phases.magnetite.molar_mass` | 0.231531 | kg/mol | derived | Blanc et al. (2012), Thermoddem V1.10 phase stoichiometry Fe3O4 | — |
| `basalt.phases.magnetite.molar_volume` | 4.452e-05 | m^3/mol | sourced | Robie & Hemingway (1995), Table 1, magnetite standard molar volume (44.52 cm^3/mol) | — |
| `basalt.trace_elements.Cr.content` | 0.00028 | kg/kg | sourced | Wilson (1997), Certified Cr = 280 mg/kg in BHVO-2 Hawaiian basalt | — |
| `basalt.trace_elements.V.content` | 0.000317 | kg/kg | sourced | Wilson (1997), Certified V = 317 mg/kg in BHVO-2 Hawaiian basalt | — |
| `basalt.trace_elements.Ni.content` | 0.000119 | kg/kg | sourced | Wilson (1997), Certified Ni = 119 mg/kg in BHVO-2 Hawaiian basalt | — |
| `basalt.trace_elements.As.content` | 1e-06 | kg/kg | assumption | — | Midpoint of uncertified GeoReM information range (~0.8-1.2 mg/kg) for BHVO-2 basalt. |
| `basalt.trace_elements.Se.content` | 8e-08 | kg/kg | assumption | — | Information-level Se abundance (~0.05-0.1 mg/kg) for tholeiitic basalt. |
| `bayer_red_mud.density` | 3050 | kg/m^3 | sourced | Gräfe et al. (2011), Bauxite residue mineralogical compilation (hematite/goethite/aluminate matrix density ~2900-3300 kg/m^3) | Dry solid grain density of iron-oxide-dominated Bayer process residue. |
| `bayer_red_mud.phases.hematite.mass_fraction` | 0.35 | 1 | sourced | Gräfe et al. (2011), Major iron oxide in Bayer residue (10-40 wt% hematite) | — |
| `bayer_red_mud.phases.hematite.molar_mass` | 0.159687 | kg/mol | derived | Blanc et al. (2012), Thermoddem V1.10 phase stoichiometry Fe2O3 | — |
| `bayer_red_mud.phases.hematite.molar_volume` | 3.027e-05 | m^3/mol | sourced | Robie & Hemingway (1995), Table 1, hematite standard molar volume (30.27 cm^3/mol) | — |
| `bayer_red_mud.phases.goethite.mass_fraction` | 0.2 | 1 | sourced | Gräfe et al. (2011), Common iron oxyhydroxide fraction (0-45 wt% goethite) | — |
| `bayer_red_mud.phases.goethite.molar_mass` | 0.088851 | kg/mol | derived | Blanc et al. (2012), Thermoddem V1.10 phase stoichiometry FeOOH | — |
| `bayer_red_mud.phases.goethite.molar_volume` | 2.082e-05 | m^3/mol | sourced | Robie & Hemingway (1995), Table 1, goethite standard molar volume (20.82 cm^3/mol) | — |
| `bayer_red_mud.phases.boehmite.mass_fraction` | 0.12 | 1 | sourced | Gräfe et al. (2011), Residual Al-oxyhydroxide (0-15 wt% boehmite) | — |
| `bayer_red_mud.phases.boehmite.molar_mass` | 0.059988 | kg/mol | derived | Blanc et al. (2012), Thermoddem V1.10 phase stoichiometry AlO(OH) | — |
| `bayer_red_mud.phases.boehmite.molar_volume` | 1.954e-05 | m^3/mol | sourced | Robie & Hemingway (1995), Table 1, boehmite standard molar volume (19.54 cm^3/mol) | — |
| `bayer_red_mud.phases.gibbsite.mass_fraction` | 0.06 | 1 | sourced | Gräfe et al. (2011), Residual trihydrate Al(OH)3 (0-10 wt% gibbsite) | — |
| `bayer_red_mud.phases.gibbsite.molar_mass` | 0.078003 | kg/mol | derived | Blanc et al. (2012), Thermoddem V1.10 phase stoichiometry Al(OH)3 | — |
| `bayer_red_mud.phases.gibbsite.molar_volume` | 3.196e-05 | m^3/mol | sourced | Robie & Hemingway (1995), Table 1, gibbsite standard molar volume (31.96 cm^3/mol) | — |
| `bayer_red_mud.phases.desilication_product.mass_fraction` | 0.17 | 1 | sourced | Gräfe et al. (2011), Desilication product (sodalite/cancrinite, 5-25 wt% in Bayer red mud) | — |
| `bayer_red_mud.phases.desilication_product.molar_mass` | 0.142052 | kg/mol | derived | Blanc et al. (2012), Thermoddem V1.10 phase stoichiometry Na(AlSi)O4 | — |
| `bayer_red_mud.phases.desilication_product.molar_volume` | 5.416e-05 | m^3/mol | sourced | Robie & Hemingway (1995), Table 1, nepheline standard molar volume (54.16 cm^3/mol) | — |
| `bayer_red_mud.phases.calcite.mass_fraction` | 0.07 | 1 | sourced | Gräfe et al. (2011), Carbonated/causticization calcite fraction (1-15 wt%) | — |
| `bayer_red_mud.phases.calcite.molar_mass` | 0.100086 | kg/mol | derived | Blanc et al. (2012), Thermoddem V1.10 phase stoichiometry CaCO3 | — |
| `bayer_red_mud.phases.calcite.molar_volume` | 3.69e-05 | m^3/mol | sourced | Parkhurst & Appelo (2013), phreeqc.dat Calcite -Vm (36.9 cm^3/mol) | — |
| `bayer_red_mud.phases.residual_naoh.mass_fraction` | 0.03 | 1 | sourced | Gräfe et al. (2011), Entrained caustic liquor alkalinity (equivalent to ~2-4 wt% residual NaOH/Na2O) | — |
| `bayer_red_mud.phases.residual_naoh.molar_mass` | 0.061979 | kg/mol | derived | Blanc et al. (2012), Thermoddem V1.10 phase stoichiometry Na2O | — |
| `bayer_red_mud.phases.residual_naoh.molar_volume` | 2.588e-05 | m^3/mol | sourced | Robie & Hemingway (1995), Table 1, Na2O standard molar volume (25.88 cm^3/mol) | — |
| `bayer_red_mud.trace_elements.Cr.content` | 0.00083 | kg/kg | sourced | Mayes et al. (2011), Ajka source red mud Cr range (733-934 mg/kg; midpoint 830 mg/kg) | — |
| `bayer_red_mud.trace_elements.V.content` | 0.00091 | kg/kg | sourced | Mayes et al. (2011), Ajka source red mud V range (860-963 mg/kg; midpoint 910 mg/kg) | — |
| `bayer_red_mud.trace_elements.Ni.content` | 0.00025 | kg/kg | sourced | Mayes et al. (2011), Ajka source red mud Ni (>250 mg/kg reported) | — |
| `bayer_red_mud.trace_elements.As.content` | 0.00011 | kg/kg | sourced | Mayes et al. (2011), Ajka source red mud As (~37-150 mg/kg; representative 110 mg/kg) | — |
| `bayer_red_mud.trace_elements.Se.content` | 5e-06 | kg/kg | assumption | — | Representative trace Se (~5 mg/kg) in bauxite residue pending site assay (Gräfe et al. 2011 notes minor Se enrichment relative to parent ore). |
| `bof_slag.density` | 3400 | kg/m^3 | sourced | Yildirim & Prezzi (2011), Table/Section on BOF slag physical properties (specific gravity ~3.3-3.5) | High particle density reflecting iron oxide (wustite) and Ca-silicate content. |
| `bof_slag.phases.larnite.mass_fraction` | 0.28 | 1 | sourced | Chaurand et al. (2007), Major beta-Ca2SiO4 (larnite) silicate phase (~10-30 wt% typical in BOF slag) | — |
| `bof_slag.phases.larnite.molar_mass` | 0.172237 | kg/mol | derived | Blanc et al. (2012), Thermoddem V1.10 phase stoichiometry Ca2SiO4 | — |
| `bof_slag.phases.larnite.molar_volume` | 5.16e-05 | m^3/mol | sourced | Robie & Hemingway (1995), Table 1, larnite standard molar volume (51.60 cm^3/mol) | — |
| `bof_slag.phases.wollastonite.mass_fraction` | 0.08 | 1 | sourced | Yildirim & Prezzi (2011), Mineralogy review: minor CaSiO3/wollastonite (~5-10 wt%) in lower-basicity slag domains | — |
| `bof_slag.phases.wollastonite.molar_mass` | 0.11616 | kg/mol | derived | Blanc et al. (2012), Thermoddem V1.10 phase stoichiometry CaSiO3 | — |
| `bof_slag.phases.wollastonite.molar_volume` | 3.993e-05 | m^3/mol | sourced | Robie & Hemingway (1995), Table 1, wollastonite standard molar volume (39.93 cm^3/mol) | — |
| `bof_slag.phases.srebrodolskite.mass_fraction` | 0.12 | 1 | sourced | Chaurand et al. (2007), Calcium-ferrite/brownmillerite-srebrodolskite matrix (~5-15 wt% in BOF slag) | — |
| `bof_slag.phases.srebrodolskite.molar_mass` | 0.436008 | kg/mol | derived | Blanc et al. (2012), Thermoddem V1.10 phase stoichiometry Ca3Fe2(OH)12 | — |
| `bof_slag.phases.srebrodolskite.molar_volume` | 0.0001545 | m^3/mol | sourced | Blanc et al. (2012), Thermoddem V1.10 Fe-hydrogarnet C3FH6 molar volume (154.5 cm^3/mol) | — |
| `bof_slag.phases.free_lime.mass_fraction` | 0.06 | 1 | sourced | Yildirim & Prezzi (2011), Free CaO range (1-10 wt%) in unweathered BOF steel slag | — |
| `bof_slag.phases.free_lime.molar_mass` | 0.056077 | kg/mol | derived | Blanc et al. (2012), Thermoddem V1.10 phase stoichiometry CaO | — |
| `bof_slag.phases.free_lime.molar_volume` | 1.676e-05 | m^3/mol | sourced | Robie & Hemingway (1995), Table 1, lime standard molar volume (16.76 cm^3/mol) | — |
| `bof_slag.phases.periclase.mass_fraction` | 0.06 | 1 | sourced | Yildirim & Prezzi (2011), BOF slag periclase (MgO) and RO solid-solution MgO component (~5-8 wt%) | — |
| `bof_slag.phases.periclase.molar_mass` | 0.040304 | kg/mol | derived | Blanc et al. (2012), Thermoddem V1.10 phase stoichiometry MgO | — |
| `bof_slag.phases.periclase.molar_volume` | 1.125e-05 | m^3/mol | sourced | Robie & Hemingway (1995), Table 1, periclase standard molar volume (11.25 cm^3/mol) | — |
| `bof_slag.phases.wustite.mass_fraction` | 0.25 | 1 | sourced | Chaurand et al. (2007), Wustite/RO solid-solution abundance (10-35 wt%) in BOF slag | — |
| `bof_slag.phases.wustite.molar_mass` | 0.068884 | kg/mol | derived | Blanc et al. (2012), Thermoddem V1.10 phase stoichiometry Fe0.947O | — |
| `bof_slag.phases.wustite.molar_volume` | 1.204e-05 | m^3/mol | sourced | Robie & Hemingway (1995), Table 1, wustite standard molar volume (12.04 cm^3/mol) | — |
| `bof_slag.phases.slag_glass.mass_fraction` | 0.15 | 1 | assumption | — | 15 wt% residual vitreous Ca-Mg-Si slag phase representing quenched interstitial melt alongside melilite. |
| `bof_slag.phases.slag_glass.molar_mass` | 0.272624 | kg/mol | derived | Blanc et al. (2012), Thermoddem V1.10 phase stoichiometry Ca2MgSi2O7 | — |
| `bof_slag.phases.slag_glass.molar_volume` | 9.281e-05 | m^3/mol | sourced | Robie & Hemingway (1995), Table 1, akermanite standard molar volume (92.81 cm^3/mol) | — |
| `bof_slag.trace_elements.Cr.content` | 0.000992 | kg/kg | sourced | Proctor et al. (2000), BOF slag arithmetic mean Cr = 992 mg/kg (hosted primarily in RO/spinel oxides per Chaurand et al. 2007) | — |
| `bof_slag.trace_elements.V.content` | 0.0005 | kg/kg | sourced | Proctor et al. (2000), BOF slag arithmetic mean V (~420-600 mg/kg; Chaurand et al. 2007 places V in brownmillerite/dicalcium silicate) | — |
| `bof_slag.trace_elements.Ni.content` | 3e-05 | kg/kg | assumption | — | Representative BOF slag Ni concentration (~30 mg/kg, within Proctor et al. 2000 <100 mg/kg BOF range). |
| `bof_slag.trace_elements.As.content` | 5e-06 | kg/kg | assumption | — | Representative BOF slag As concentration (~5 mg/kg, within Proctor et al. 2000 low-ppm slag range). |
| `bof_slag.trace_elements.Se.content` | 2e-06 | kg/kg | assumption | — | Representative BOF slag Se concentration (~2 mg/kg, within Proctor et al. 2000 low-ppm slag range). |
| `fly_ash_c.density` | 2600 | kg/m^3 | sourced | National Institute of Standards and Technology, High-Ca sub-bituminous Class C fly ash typical solid density (~2550-2700 kg/m^3) | Higher particle density than Class F due to Ca-rich glass and free CaO. |
| `fly_ash_c.phases.ca_rich_glass.mass_fraction` | 0.35 | 1 | derived | National Institute of Standards and Technology, High-Ca (~18-26 wt% CaO) depolymerized Ca-aluminosilicate glass fraction | — |
| `fly_ash_c.phases.ca_rich_glass.molar_mass` | 0.274197 | kg/mol | derived | Blanc et al. (2012), Thermoddem V1.10 phase stoichiometry Ca2(Al2Si)O7 | — |
| `fly_ash_c.phases.ca_rich_glass.molar_volume` | 9.024e-05 | m^3/mol | sourced | Robie & Hemingway (1995), Table 1, gehlenite standard molar volume (90.24 cm^3/mol) | — |
| `fly_ash_c.phases.aluminosilicate_glass_sio2.mass_fraction` | 0.22 | 1 | derived | Izquierdo & Querol (2012), Class C siliceous glass fraction (~20-35 wt% Amorphous_silica balance) | — |
| `fly_ash_c.phases.aluminosilicate_glass_sio2.molar_mass` | 0.060083 | kg/mol | derived | Blanc et al. (2012), Thermoddem V1.10 phase stoichiometry SiO2 | — |
| `fly_ash_c.phases.aluminosilicate_glass_sio2.molar_volume` | 2.727e-05 | m^3/mol | sourced | Robie & Hemingway (1995), Silica glass/vitreous SiO2 molar volume (27.27 cm^3/mol) | — |
| `fly_ash_c.phases.aluminosilicate_glass_alsi.mass_fraction` | 0.1 | 1 | derived | Izquierdo & Querol (2012), Class C aluminosilicate glass component (~10 wt% Al2SiO5 balance) | — |
| `fly_ash_c.phases.aluminosilicate_glass_alsi.molar_mass` | 0.162043 | kg/mol | derived | Blanc et al. (2012), Thermoddem V1.10 phase stoichiometry Al2SiO5 | — |
| `fly_ash_c.phases.aluminosilicate_glass_alsi.molar_volume` | 4.99e-05 | m^3/mol | sourced | Robie & Hemingway (1995), Table 1, sillimanite standard molar volume (49.90 cm^3/mol) | — |
| `fly_ash_c.phases.mullite.mass_fraction` | 0.12 | 1 | sourced | Izquierdo & Querol (2012), Reduced crystalline mullite in sub-bituminous Class C fly ash (~8-15 wt%) | — |
| `fly_ash_c.phases.mullite.molar_mass` | 0.426046 | kg/mol | derived | Blanc et al. (2012), Thermoddem V1.10 phase stoichiometry Al6Si2O13 | — |
| `fly_ash_c.phases.mullite.molar_volume` | 0.00013455 | m^3/mol | sourced | Robie & Hemingway (1995), Table 1, mullite standard molar volume (134.55 cm^3/mol) | — |
| `fly_ash_c.phases.quartz.mass_fraction` | 0.08 | 1 | sourced | Izquierdo & Querol (2012), Crystalline quartz (~5-10 wt%) in sub-bituminous coal fly ash | — |
| `fly_ash_c.phases.quartz.molar_mass` | 0.060083 | kg/mol | derived | Blanc et al. (2012), Thermoddem V1.10 phase stoichiometry SiO2 | — |
| `fly_ash_c.phases.quartz.molar_volume` | 2.267e-05 | m^3/mol | sourced | Parkhurst & Appelo (2013), phreeqc.dat Quartz -Vm (22.67 cm^3/mol) | — |
| `fly_ash_c.phases.free_lime.mass_fraction` | 0.08 | 1 | sourced | Izquierdo & Querol (2012), High-calcium Class C fly ash reactive free CaO/C-A phases (~2-15 wt%) | — |
| `fly_ash_c.phases.free_lime.molar_mass` | 0.056077 | kg/mol | derived | Blanc et al. (2012), Thermoddem V1.10 phase stoichiometry CaO | — |
| `fly_ash_c.phases.free_lime.molar_volume` | 1.676e-05 | m^3/mol | sourced | Robie & Hemingway (1995), Table 1, lime standard molar volume (16.76 cm^3/mol) | — |
| `fly_ash_c.phases.hematite.mass_fraction` | 0.05 | 1 | sourced | National Institute of Standards and Technology, Certified Fe content (~6 wt% Fe2O3 equivalent represented as hematite) | — |
| `fly_ash_c.phases.hematite.molar_mass` | 0.159687 | kg/mol | derived | Blanc et al. (2012), Thermoddem V1.10 phase stoichiometry Fe2O3 | — |
| `fly_ash_c.phases.hematite.molar_volume` | 3.027e-05 | m^3/mol | sourced | Robie & Hemingway (1995), Table 1, hematite standard molar volume (30.27 cm^3/mol) | — |
| `fly_ash_c.trace_elements.Cr.content` | 6.8e-05 | kg/kg | sourced | National Institute of Standards and Technology, NIST SRM 2691 information value Cr = 68 mg/kg | — |
| `fly_ash_c.trace_elements.V.content` | 0.00015 | kg/kg | assumption | — | Typical sub-bituminous Class C fly ash V (~150 mg/kg within Izquierdo & Querol 2012 coal ash range 50-400 mg/kg; omitted on SRM 2691 certificate). |
| `fly_ash_c.trace_elements.Ni.content` | 5.3e-05 | kg/kg | sourced | National Institute of Standards and Technology, NIST SRM 2691 information value Ni = 53 mg/kg | — |
| `fly_ash_c.trace_elements.As.content` | 3e-05 | kg/kg | sourced | National Institute of Standards and Technology, NIST SRM 2691 information value As = 30 mg/kg | — |
| `fly_ash_c.trace_elements.Se.content` | 5e-06 | kg/kg | assumption | — | Representative Class C Se (~5 mg/kg within Izquierdo & Querol 2012 coal ash range; omitted on SRM 2691 certificate). |
| `fly_ash_f.density` | 2300 | kg/m^3 | sourced | Chancey et al. (2010), Class F fly ash particle specific gravity (~2.2-2.4) and QXRD characterization | Lower bulk particle density than Class C due to high-silica cenospheres and lower Ca/Fe content. |
| `fly_ash_f.phases.aluminosilicate_glass_sio2.mass_fraction` | 0.42 | 1 | derived | Chancey et al. (2010), Class F amorphous glass (~50-85 wt% total; siliceous network component) | 0.42 Amorphous_silica + 0.23 Sillimanite represents 65 wt% low-Ca aluminosilicate glass. |
| `fly_ash_f.phases.aluminosilicate_glass_sio2.molar_mass` | 0.060083 | kg/mol | derived | Blanc et al. (2012), Thermoddem V1.10 phase stoichiometry SiO2 | — |
| `fly_ash_f.phases.aluminosilicate_glass_sio2.molar_volume` | 2.727e-05 | m^3/mol | sourced | Robie & Hemingway (1995), Silica glass/vitreous SiO2 molar volume (27.27 cm^3/mol) | — |
| `fly_ash_f.phases.aluminosilicate_glass_alsi.mass_fraction` | 0.23 | 1 | derived | Chancey et al. (2010), Class F amorphous glass (aluminosilicate network component alongside silica glass) | — |
| `fly_ash_f.phases.aluminosilicate_glass_alsi.molar_mass` | 0.162043 | kg/mol | derived | Blanc et al. (2012), Thermoddem V1.10 phase stoichiometry Al2SiO5 | — |
| `fly_ash_f.phases.aluminosilicate_glass_alsi.molar_volume` | 4.99e-05 | m^3/mol | sourced | Robie & Hemingway (1995), Table 1, sillimanite standard molar volume (49.90 cm^3/mol) | — |
| `fly_ash_f.phases.mullite.mass_fraction` | 0.22 | 1 | sourced | Chancey et al. (2010), Class F crystalline mullite abundance (~15-35 wt% by QXRD) | — |
| `fly_ash_f.phases.mullite.molar_mass` | 0.426046 | kg/mol | derived | Blanc et al. (2012), Thermoddem V1.10 phase stoichiometry Al6Si2O13 | — |
| `fly_ash_f.phases.mullite.molar_volume` | 0.00013455 | m^3/mol | sourced | Robie & Hemingway (1995), Table 1, mullite standard molar volume (134.55 cm^3/mol) | — |
| `fly_ash_f.phases.quartz.mass_fraction` | 0.08 | 1 | sourced | Chancey et al. (2010), Class F crystalline quartz abundance (~3-10 wt% by QXRD) | — |
| `fly_ash_f.phases.quartz.molar_mass` | 0.060083 | kg/mol | derived | Blanc et al. (2012), Thermoddem V1.10 phase stoichiometry SiO2 | — |
| `fly_ash_f.phases.quartz.molar_volume` | 2.267e-05 | m^3/mol | sourced | Parkhurst & Appelo (2013), phreeqc.dat Quartz -Vm (22.67 cm^3/mol) | — |
| `fly_ash_f.phases.hematite.mass_fraction` | 0.05 | 1 | sourced | Chancey et al. (2010), Class F crystalline iron oxide (hematite/spinel ~3-8 wt%) | — |
| `fly_ash_f.phases.hematite.molar_mass` | 0.159687 | kg/mol | derived | Blanc et al. (2012), Thermoddem V1.10 phase stoichiometry Fe2O3 | — |
| `fly_ash_f.phases.hematite.molar_volume` | 3.027e-05 | m^3/mol | sourced | Robie & Hemingway (1995), Table 1, hematite standard molar volume (30.27 cm^3/mol) | — |
| `fly_ash_f.trace_elements.Cr.content` | 0.0001982 | kg/kg | sourced | National Institute of Standards and Technology, Certified Cr = 198.2 ± 4.7 mg/kg in NIST SRM 1633b Class F coal fly ash | — |
| `fly_ash_f.trace_elements.V.content` | 0.0002957 | kg/kg | sourced | National Institute of Standards and Technology, Certified V = 295.7 ± 3.6 mg/kg in NIST SRM 1633b Class F coal fly ash | — |
| `fly_ash_f.trace_elements.Ni.content` | 0.0001206 | kg/kg | sourced | National Institute of Standards and Technology, Certified Ni = 120.6 ± 1.8 mg/kg in NIST SRM 1633b Class F coal fly ash | — |
| `fly_ash_f.trace_elements.As.content` | 0.0001362 | kg/kg | sourced | National Institute of Standards and Technology, Certified As = 136.2 ± 2.6 mg/kg in NIST SRM 1633b Class F coal fly ash | — |
| `fly_ash_f.trace_elements.Se.content` | 1.026e-05 | kg/kg | sourced | National Institute of Standards and Technology, Certified Se = 10.26 ± 0.17 mg/kg in NIST SRM 1633b Class F coal fly ash | — |
| `host_granitoid.density` | 2670 | kg/m^3 | sourced | Jones et al. (2019), Mineral Mountains batholith granitoid bulk grain density (~2650-2700 kg/m^3) | Quartz monzonite / granodiorite basement grain density. |
| `host_granitoid.phases.quartz.mass_fraction` | 0.3 | 1 | sourced | Jones et al. (2019), Mineral Mountains granitoid modal quartz (~25-32 wt%; felsic phases 90-97 wt%) | — |
| `host_granitoid.phases.quartz.molar_mass` | 0.060083 | kg/mol | derived | Blanc et al. (2012), Thermoddem V1.10 phase stoichiometry SiO2 | — |
| `host_granitoid.phases.quartz.molar_volume` | 2.267e-05 | m^3/mol | sourced | Parkhurst & Appelo (2013), phreeqc.dat Quartz -Vm (22.67 cm^3/mol) | — |
| `host_granitoid.phases.k_feldspar.mass_fraction` | 0.26 | 1 | sourced | Jones et al. (2019), Mineral Mountains granitoid alkali feldspar abundance (~22-30 wt%) | — |
| `host_granitoid.phases.k_feldspar.molar_mass` | 0.278327 | kg/mol | derived | Blanc et al. (2012), Thermoddem V1.10 phase stoichiometry K(AlSi3)O8 | — |
| `host_granitoid.phases.k_feldspar.molar_volume` | 0.00010872 | m^3/mol | sourced | Robie & Hemingway (1995), Table 1, microcline standard molar volume (108.72 cm^3/mol) | — |
| `host_granitoid.phases.plagioclase_albite.mass_fraction` | 0.247 | 1 | derived | Jones et al. (2019), Modal plagioclase (~36 wt% total) partitioned at SPEC §4 An30 oligoclase-andesine ratio | 24.7 wt% Albite + 11.3 wt% Anorthite yields an exact 70:30 Na:Ca molar ratio (An30.0). |
| `host_granitoid.phases.plagioclase_albite.molar_mass` | 0.262218 | kg/mol | derived | Blanc et al. (2012), Thermoddem V1.10 phase stoichiometry NaAlSi3O8 | — |
| `host_granitoid.phases.plagioclase_albite.molar_volume` | 0.00010007 | m^3/mol | sourced | Robie & Hemingway (1995), Table 1, low albite standard molar volume (100.07 cm^3/mol) | — |
| `host_granitoid.phases.plagioclase_anorthite.mass_fraction` | 0.113 | 1 | derived | Jones et al. (2019), Modal plagioclase (~36 wt% total) partitioned at SPEC §4 An30 oligoclase-andesine ratio | — |
| `host_granitoid.phases.plagioclase_anorthite.molar_mass` | 0.278203 | kg/mol | derived | Blanc et al. (2012), Thermoddem V1.10 phase stoichiometry Ca(Al2Si2)O8 | — |
| `host_granitoid.phases.plagioclase_anorthite.molar_volume` | 0.00010079 | m^3/mol | sourced | Robie & Hemingway (1995), Table 1, anorthite standard molar volume (100.79 cm^3/mol) | — |
| `host_granitoid.phases.biotite_phlogopite.mass_fraction` | 0.04 | 1 | derived | Jones et al. (2019), Mafic biotite abundance (~3-10% mafic/accessory; 8 wt% split 50:50 Mg:Fe mica) | — |
| `host_granitoid.phases.biotite_phlogopite.molar_mass` | 0.417254 | kg/mol | derived | Blanc et al. (2012), Thermoddem V1.10 phase stoichiometry KMg3(AlSi3)O10(OH)2 | — |
| `host_granitoid.phases.biotite_phlogopite.molar_volume` | 0.00014966 | m^3/mol | sourced | Robie & Hemingway (1995), Table 1, phlogopite standard molar volume (149.66 cm^3/mol) | — |
| `host_granitoid.phases.biotite_annite.mass_fraction` | 0.04 | 1 | derived | Jones et al. (2019), Mafic biotite abundance (8 wt% split 50:50 Mg:Fe end-members) | Provides Fe(II) for rock-buffered anoxic redox baseline in Stage 0/1 (SPEC §6.4). |
| `host_granitoid.phases.biotite_annite.molar_mass` | 0.511874 | kg/mol | derived | Blanc et al. (2012), Thermoddem V1.10 phase stoichiometry KFe3(AlSi3)O10(OH)2 | — |
| `host_granitoid.phases.biotite_annite.molar_volume` | 0.00015432 | m^3/mol | sourced | Robie & Hemingway (1995), Table 1 / Thermoddem annite molar volume (154.32 cm^3/mol) | — |
| `host_granitoid.trace_elements.Cr.content` | 2e-05 | kg/kg | sourced | Wilson (1998), Recommended Cr = 20 ± 6 mg/kg in USGS GSP-2 granodiorite | — |
| `host_granitoid.trace_elements.V.content` | 5.2e-05 | kg/kg | sourced | Wilson (1998), Recommended V = 52 ± 4 mg/kg in USGS GSP-2 granodiorite | — |
| `host_granitoid.trace_elements.Ni.content` | 1.7e-05 | kg/kg | sourced | Wilson (1998), Recommended Ni = 17 ± 2 mg/kg in USGS GSP-2 granodiorite | — |
| `host_granitoid.trace_elements.As.content` | 1.5e-06 | kg/kg | assumption | — | Upper-crustal granitoid As baseline (~1.5 mg/kg; uncertified in USGS GSP-2 certificate). |
| `host_granitoid.trace_elements.Se.content` | 1e-07 | kg/kg | assumption | — | Upper-crustal granitoid Se baseline (~0.1 mg/kg; uncertified in USGS GSP-2 certificate). |
| `lime.density` | 2240 | kg/m^3 | sourced | Robie & Hemingway (1995), Table 1, portlandite crystal density (~2241 kg/m^3 from Vm = 33.056 cm^3/mol) | Pure Ca(OH)2 crystal density. |
| `lime.phases.portlandite.mass_fraction` | 1 | 1 | assumption | — | SPEC §6.4 defines hydrated lime additive as pure Ca(OH)2 (portlandite) benchmark. |
| `lime.phases.portlandite.molar_mass` | 0.074092 | kg/mol | derived | Blanc et al. (2012), Thermoddem V1.10 phase stoichiometry Ca(OH)2 | — |
| `lime.phases.portlandite.molar_volume` | 3.306e-05 | m^3/mol | sourced | Robie & Hemingway (1995), Table 1, portlandite standard molar volume (33.056 cm^3/mol) | — |
| `lime.trace_elements.Cr.content` | 1e-05 | kg/kg | assumption | — | Baseline low-impurity commercial limestone hydrated lime assumption (10 mg/kg Cr pending supplier assay). |
| `lime.trace_elements.V.content` | 1.5e-05 | kg/kg | assumption | — | Baseline limestone-derived hydrated lime assumption (15 mg/kg V pending supplier assay). |
| `lime.trace_elements.Ni.content` | 5e-06 | kg/kg | assumption | — | Baseline limestone-derived hydrated lime assumption (5 mg/kg Ni pending supplier assay). |
| `lime.trace_elements.As.content` | 1e-06 | kg/kg | assumption | — | Baseline limestone-derived hydrated lime assumption (1 mg/kg As pending supplier assay). |
| `lime.trace_elements.Se.content` | 2e-07 | kg/kg | assumption | — | Baseline limestone-derived hydrated lime assumption (0.2 mg/kg Se pending supplier assay). |
| `olivine.density` | 3310 | kg/m^3 | sourced | Hangx & Spiers (2009), Section 2: Åheim/Twin Sisters Fo90 dunite control density (~3310 kg/m^3) | Dense ultramafic dunite grain density dominated by Fo90 olivine. |
| `olivine.phases.forsterite.mass_fraction` | 0.822 | 1 | derived | Hangx & Spiers (2009), Section 2: Fo90-93 dunite (>90-95 wt% olivine) normalized to Fo90 molar ratio | 82.2 wt% Forsterite + 13.2 wt% Fayalite gives exact Fo90.0 molar Mg/(Mg+Fe). |
| `olivine.phases.forsterite.molar_mass` | 0.140691 | kg/mol | derived | Blanc et al. (2012), Thermoddem V1.10 phase stoichiometry Mg2SiO4 | — |
| `olivine.phases.forsterite.molar_volume` | 4.365e-05 | m^3/mol | sourced | Robie & Hemingway (1995), Table 1, forsterite standard molar volume (43.65 cm^3/mol) | — |
| `olivine.phases.fayalite.mass_fraction` | 0.132 | 1 | derived | Hangx & Spiers (2009), Section 2: Fo90 olivine iron end-member component | 13.2 wt% Fe2SiO4 complements 82.2 wt% Mg2SiO4 at Fo90. |
| `olivine.phases.fayalite.molar_mass` | 0.203771 | kg/mol | derived | Blanc et al. (2012), Thermoddem V1.10 phase stoichiometry Fe2SiO4 | — |
| `olivine.phases.fayalite.molar_volume` | 4.628e-05 | m^3/mol | sourced | Robie & Hemingway (1995), Table 1, fayalite standard molar volume (46.28 cm^3/mol) | — |
| `olivine.phases.enstatite.mass_fraction` | 0.036 | 1 | derived | Hangx & Spiers (2009), Section 2: accessory orthopyroxene (<5-10% total accessory assemblage) | — |
| `olivine.phases.enstatite.molar_mass` | 0.100387 | kg/mol | derived | Blanc et al. (2012), Thermoddem V1.10 phase stoichiometry MgSiO3 | — |
| `olivine.phases.enstatite.molar_volume` | 3.131e-05 | m^3/mol | sourced | Robie & Hemingway (1995), Table 1, clinoenstatite/enstatite standard molar volume (31.31 cm^3/mol) | — |
| `olivine.phases.spinel_oxide.mass_fraction` | 0.01 | 1 | assumption | — | 1.0 wt% accessory Cr-spinel/magnetite phase consistent with <10% dunite accessories; Magnetite used as db_phase so Cr release is governed solely by DTS-2b trace_elements without stoichiometric Cr double-counting. |
| `olivine.phases.spinel_oxide.molar_mass` | 0.231531 | kg/mol | derived | Blanc et al. (2012), Thermoddem V1.10 phase stoichiometry Fe3O4 | — |
| `olivine.phases.spinel_oxide.molar_volume` | 4.452e-05 | m^3/mol | sourced | Robie & Hemingway (1995), Table 1, magnetite standard molar volume (44.52 cm^3/mol) | — |
| `olivine.trace_elements.Cr.content` | 0.00155 | kg/kg | sourced | Wilson, Certified/recommended Cr = 1550 mg/kg in DTS-2b Twin Sisters dunite | — |
| `olivine.trace_elements.V.content` | 2.2e-05 | kg/kg | sourced | Wilson, Recommended V = 22 mg/kg in DTS-2b Twin Sisters dunite | — |
| `olivine.trace_elements.Ni.content` | 0.00378 | kg/kg | sourced | Wilson, Certified Ni = 3780 mg/kg substituting in olivine (DTS-2b) | — |
| `olivine.trace_elements.As.content` | 1e-07 | kg/kg | assumption | — | Ultramafic dunite As information bound (<0.1-0.5 mg/kg in DTS-2b; below routine quantification). |
| `olivine.trace_elements.Se.content` | 2e-08 | kg/kg | assumption | — | Ultramafic dunite Se detection-limit bound (<0.05 mg/kg in DTS-2b). |

# Mineral kinetics for the batch experiments

Each reagent constituent has a separate PHREEQC kinetic inventory. Newly precipitated calcite, magnesite, quartz and chalcedony each have another inventory, initially empty. This preserves the distinction between consumption of a trace-element host and deposition of the same mineral. The chemistry engine takes elemental stoichiometry from the named Thermoddem phase in each `-formula` entry. The coefficients, units and source locators are in the [kinetic registry](../data/registry/kinetics.yaml).

## Dissolution

Initial area is apportioned by constituent mass, using the reagent density and particle diameter from SPEC §6.3. A surviving grain retains a fraction $(M/M_0)^{2/3}$ of its initial area. PHREEQC evaluates activities, saturation ratio $\Omega$, temperature and reaction progress at its internal integration steps. The primary flux vanishes at saturation, under supersaturation and on exhaustion. The registry specifies each available acid, neutral, base or carbonate term. The carbonate mechanism uses the activity of dissolved CO₂ as corrected by Weiss et al. [Palandri & Kharaka (2004)](https://doi.org/10.3133/ofr20041068) · [Weiss et al. (2025), eq. 4](https://doi.org/10.1016/j.apgeochem.2025.106611)

The two basalt constituents represented by diopside share stoichiometry and a saturation ratio. The crystalline fraction uses the pyroxene rate. The glass fraction uses the geometric-area Si release law of Gislason & Oelkers and releases one mole of diopside per two moles of Si. Their finite surface-site expression gives a dissolution plateau in Al-free water. Its exchange constant $K_4$ and the use of diopside saturation near equilibrium are assumptions. [Gislason & Oelkers (2003), eqs. 12–14](https://doi.org/10.1016/S0016-7037(03)00176-5)

| Model constituent | Basis for the forward rate |
| --- | --- |
| Hedenbergite, slag glass represented by akermanite | Diopside |
| Fe hydrogarnet C3FH6, RO phase represented by wüstite | Andradite and magnetite, respectively |
| Periclase, boehmite | Brucite and gibbsite, respectively |
| Ca-rich glass represented by gehlenite | Anorthite |
| Sillimanite glass proxy, crystalline mullite | Kyanite, with positive activation energy as discussed in §3.2.3 of the compilation |
| Annite | Biotite |
| Residual caustic represented by Na₂O | CaO dissolution rate analogue |

These assignments are assumptions, including when the analogue itself has a measured coefficient. The larnite and lime reference rates use the authors’ 20 °C water experiments as room-temperature anchors. Portlandite uses an ambient cement-model coefficient. Their activation energies are borrowed from wollastonite or brucite. Each analogue has independently editable registry entries. [Nicoleau et al. (2013), table 11](https://doi.org/10.1016/j.cemconres.2013.01.017) · [Feng et al. (2014)](https://doi.org/10.1016/j.cemconcomp.2014.01.006)

## Nucleation, growth and redissolution

For $\Omega>1$, a continuous nucleation term adds an effective mass of nuclei at a molar rate

\[
\dot n_{\rm nuc}=m_{\rm water}\,J_0\exp\!\left[-\frac{B}{T^3(\ln\Omega)^2}\right].
\]

$J_0$ has units of mol per kg of water per second and $B$ has units of K³. Each mineral has its own registry entries. The four phases share initial trial values because the study has no induction measurements for these substrates. The expression represents mean production of nuclei and tends continuously to zero at saturation. Increasing the water mass increases the amount produced proportionately.

The seeded growth rate acts on surviving grains of the same mineral plus new solid. Each mole of new solid contributes area $6V_m/d_c$, where $d_c$ is an assumed effective crystallite diameter. Undersaturated fluid can redissolve deposited material.

| Product | Growth flux per unit surface area |
| --- | --- |
| Calcite | A reversible approximation uses the Table 33 forward flux times $\Omega^{2/3}-1$. The exponent comes from the [PHREEQC calcite example](https://wwwbrr.cr.usgs.gov/projects/GWC_coupled/phreeqc/phreeqc3-html/phreeqc3-32.htm). |
| Magnesite | The 100 °C growth fit is proportional to $(\Omega-1)^2$. Applying the later 100–200 °C activation energy to that fixed-composition fit is an assumption. Growth away from the measured conditions is especially uncertain. [Saldi et al. (2009)](https://doi.org/10.1016/j.gca.2009.06.035) · [Saldi et al. (2012), fig. 7](https://doi.org/10.1016/j.gca.2011.12.005) |
| Quartz and chalcedony | The reverse rate constant from Table 6 multiplies the dissolved silicic acid activity excess $a_{\rm H_4SiO_4}(1-1/\Omega)$. Each phase has its own saturation ratio. [Rimstidt & Barnes (1980)](https://doi.org/10.1016/0016-7037(80)90220-3) |

The kinetic library returns primary-only blocks when a scenario requests equilibrium secondary precipitation as an upper bound. The batch builder supplies that equilibrium assemblage. The two outputs should be evaluated together in the stage 0 experiments.

## Integration

Because growth area is proportional to new mass, new-phase inventories are numerically fragile. PHREEQC sets any kinetic reactant to exactly zero once one integration interval removes more than its starting inventory. For a new phase that removes its growth area, so the phase stays at a reported zero while the fluid remains supersaturated. Batch runs with kinetic new phases therefore integrate with backward Euler (CVODE maximum order 1), in 10 equal-ratio sub-intervals per decade of elapsed time. A guard fails any run that still loses a material new-phase inventory this way. The causes, the tests and the remaining risk are in the [T0.10a validation note](validation/t010a.md).

## Verification

The acceptance tests execute the rendered blocks with the selected Thermoddem database and pressure overlay. The [reference flux fixture](../tests/fixtures/primary_flux_ph3.csv) is the arithmetic sum of the tabulated Arrhenius terms at pH 3, unit area and negligible saturation and dissolved CO₂. The tests measure initial slopes from PHREEQC mole transfer at 25 °C and 200 °C. Separate cases cover dissolved-Al inhibition of glass, aqueous CO₂, all four initially unseeded and seeded products, near-equilibrium rates and redissolution. The 1% acceptance tolerance applies to implementation of the specified laws. Experimental uncertainty in the underlying coefficients is larger.

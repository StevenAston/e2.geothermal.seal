$name
  -start
  10 moles = 0
  20 omega = SR("$phase")
  30 thermal = (1 / $reference_k - 1 / TK) / $gas_constant
  40 area = 0
  45 IF M > 0 THEN area = M * PARM(1)
  50 IF omega > 1 THEN GOTO 100
  60 IF M <= 0 OR omega = 1 THEN GOTO 2000
  70 flux = $dissolution
  80 moles = area * flux * TIME
  90 GOTO 2000
  100 REM Existing crystals of this phase also provide growth surfaces.
$seed_lines
  1000 growth = $growth
  1010 barrier = $barrier / (TK^3 * LOG(omega)^2)
  1020 nuclei = TOT("water") * $prefactor * EXP(-barrier)
  1030 moles = -(area * growth + nuclei) * TIME
  2000 SAVE moles
  -end

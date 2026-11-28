$name
  -start
  10 moles = 0
  20 omega = SR("$phase")
  30 IF M <= 0 OR omega >= 1 THEN GOTO 100
  40 thermal = (1 / $reference_k - 1 / TK) / $gas_constant
  50 area = PARM(1) * (M / M0)^(2/3)
  60 flux = $dissolution
  70 moles = area * flux * TIME
  100 SAVE moles
  -end

; hookdat.s: the hook's tables and variables (hookres.s's), all data: h4.s puts them in the pad that
; page-aligns U when they fit there (HDATN bytes, hookcfg.inc), else hookres.s at its end. Nothing in
; it is code, and nothing here relies on its address but ctab's order (kcmd's offsets) and hz's 5 bytes.
hdats:
ctab:
ci0:    .byte "I0"
c7e:    .byte "M-W", $7e, $00, $01, $00
cmr:    .byte "M-R", $22, $00, 1
cmw:    .byte "M-W", $00, $05, $00
cme:    .byte "M-E", $00, $05
.ifdef H81
cmt:    .byte "M-R", $e9, $a6, 1
.else
cmt:    .byte "M-R", $c6, $e5, 1
.endif
bo:     .byte 0, 0
bn:     .byte 0, 0
kst:    .byte 0, 0
hvx:    .word hrti, $fce2, hrti ; NMI, (reset: the ROM's), IRQ
hv:     .byte $40
hsp:    .byte 0
hsa:    .byte 0
hz:     .res 5
hcra:   .byte 0
hcrb:   .byte 0
hmd:    .byte 0                 ; 0 a load, $80 a save (the stub's X)
hst:    .byte 0                 ; bit 7 clear: a name of "*" (hm5; h7e)
hd11:   .byte 0
hd15:   .byte 0
hvec:   .res 6
dsv:    .byte 0                 ; ld.s's (tuc, mkut, plan): here, they keep qstub in place (hookcold.s)
mcnt:   .byte 0
hdate:
.assert hdate - hdats = HDATN, error, "hookdat: HDATN is not its size"

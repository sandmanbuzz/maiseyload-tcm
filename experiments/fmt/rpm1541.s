; rpm1541: the 1541's spindle speed, measured by the drive itself (no strobe needed). Run as job $E0 on
; buffer 0 (the DOS seeks to the job's track and spins up first). From one sector header to the same
; header NREV revolutions later, timed with VIA1's timer 1 (free-running; the DOS does not use VIA1's
; timers). Every sync is stamped at its start, so the 16-bit timer never wraps unseen (a sync comes
; every ~10 ms; a wrap takes 65.5 ms). Each wrap is 65,537 cycles, read as 65,536: under 0.01 %.
; The header is matched by its GCR bytes 1 to 4 after the $52: they hold the sector number.
; RES (buffer 1): +0 job status we return (1 done, 3 no sync within ~0.7 s), +1..3 cycles (24-bit, low first),
; +4 revolutions, +5 headers seen (status 4: 256 headers without NREV matches), +6 the DOS's track ($22), REF+0..3 the header's GCR bytes 1..4. RPM = 60e6 * NREV / cycles (the drive's clock is 1 MHz exactly).
VIA2  = $1c00
DATA  = $1c01
T1L   = $1804
T1H   = $1805
L1L   = $1806
L1H   = $1807
ACR   = $180b
NREV  = 4
RES   = $0480                 ; buffer 1, after the code's tail (free: only the command channel is open)
REF   = $0488
LAST  = $048c
TMP   = $0490

        .org $0300
        lda ACR
        pha
        lda #$40                ; T1 free-running, PB7 not driven (put back at the end)
        sta ACR
        lda #$ff
        sta L1L
        sta L1H
        sta T1L
        sta T1H                 ; loads and starts the counter
        ; a header, and its bytes 1..4
hd:     jsr rdh
        bcs no
        bne hd
        ldx #3
hd1:    lda TMP+1,x
        sta REF,x
        dex
        bpl hd1
        ldx #4                  ; cycles and counts from this header's sync on (LAST was set there)
        lda #0
zr:     sta RES+1,x
        dex
        bpl zr
rv:     jsr rdh
        bcs no
        bne rv
        inc RES+5               ; headers seen: 256 without NREV matches is a failure
        beq bad
        ldx #3
rv1:    lda TMP+1,x
        cmp REF,x
        bne rv
        dex
        bpl rv1
        inc RES+4
        lda RES+4
        cmp #NREV
        bne rv
        lda #1
        .byte $2c
bad:    lda #4
        .byte $2c
no:     lda #3
        sta RES
        lda $22                 ; the track the DOS put the head on
        sta RES+6
        lda RES
        tay
        pla
        sta ACR
        tya
        jmp $f969               ; the job ends with status A

; sync: carry clear at the end of the next sync (stamped at its start), set after ~0.7 s without one
sync:   ldx #0
        ldy #0
s0:     bit VIA2                ; out of the sync we may be in
        bmi s1
        dex
        bne s0
        dey
        bne s0                  ; no way out: s1 runs out at once
s1:     bit VIA2
        bpl s2                  ; a sync starts
        dex
        bne s1
        dey
        bne s1
        sec
        rts
s2:     jsr stamp
s3:     bit VIA2
        bpl s3                  ; to its end
        lda DATA
        clv
        clc
        rts

; rdh: carry set when no sync came; else the next block's first 5 GCR bytes in TMP, Z set if a header
; ($52 first). Unrolled: 12 cycles a byte, well inside the 26 us of the fastest zone.
rdh:    jsr sync
        bcs :+
        .repeat 5, i
        bvc *
        clv
        lda DATA
        sta TMP+i
        .endrep
        lda TMP
        cmp #$52
        clc
:       rts

; stamp: RES+1..3 += LAST - now; LAST = now
stamp:  lda T1H
        ldx T1L
        cmp T1H
        bne stamp
        pha
        txa
        sec
        eor #$ff                ; -now + LAST: LAST + ~now + 1
        adc LAST
        sta LAST                ; scratch: delta low
        pla
        pha
        eor #$ff
        adc LAST+1
        tay                     ; delta high
        clc
        lda LAST
        adc RES+1
        sta RES+1
        tya
        adc RES+2
        sta RES+2
        bcc :+
        inc RES+3
:       stx LAST
        pla
        sta LAST+1
        rts

.assert * <= RES, error, "code runs into RES"

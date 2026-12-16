; hookcold.s: hookres.s's hstop, hqd and hrest (cold code, called by jsr from anywhere), placed by ld.s before
; ldres.inc: with the LOAD's arrays out of the resident part (UT4's next page) and dsv, mcnt in hookdat.s,
; this keeps qstub where it was (86b1f17), so that h4's sn sends QUIT's stub with the same page crossings
; in cb's lda (ip),y (plain: none; -ON: from y = $B6).
; hstop (cmd's): RUN/STOP between commands, read from the keyboard (IRQs are off): QUIT, the state back,
; the DOS back, and BREAK as the ROM's ILOAD answers it (C set, A 0; the keyboard buffer emptied)
hstop:  lda $dc01
        bmi hr9
        ldx hsp
        txs
        lda #9                  ; rst 9: RUN/STOP
        sta rst
        jsr hqd
        lda #0
        sta $c6
        sec
        clv
        jmp hout
; hqd: QUIT, the state back (hrest), the DOS back (dwait: its C); hrd: without the QUIT
hqd:    jsr quit
hrd:    jsr hrest
        jmp dwait

; hrest: the KERNAL's state back: CIA 1 timer A (the jiffy IRQ; h4 ran both timers from $FFFF) from the latch
; IOINIT sets and the control registers as they were (force load), the bus port, IRQs still off
hrest:  sei
        lda $02a6
        beq hr1
        lda #$25                ; PAL: $4025
        ldx #$40
        bne hr2
hr1:    lda #$95                ; NTSC: $4295
        ldx #$42
hr2:    sta $dc04
        stx $dc05
        lda hcra
        ora #$10
        sta $dc0e
        lda hcrb
        and #$ef
        sta $dc0f
        lda $dc0d
        lda sdd00
        sta $dd00
        lda sdd02
        sta $dd02
hr9:    rts


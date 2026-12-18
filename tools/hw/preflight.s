; Media pre-flight: read every sector of the disk in device 8 by the drive's own job queue and keep, per sector,
; the job result and two sums of its 256 bytes. Nothing is written to the disk. tools/hw/preflight.py builds,
; starts (runners:run_prg) and reads this; tools/test_preflight.py and experiments/gcr/test_preflight.py test it.
;
; C64 side: KERNAL calls only (stock or JiffyDOS), command channel only: M-W the drive code once, then per track
; M-W its number and sector count, M-E, M-R the results (3 bytes a sector) into RES+16.. in track order.
; RES+0..1 "PF" when done, RES+2 status (0 ok, $40 the drive code did not run for a track, else the KERNAL
; error or $80|ST), RES+3 the track reached. The host clears RES first, so an old run cannot pass for this one.
;
; Drive side ($0500, job buffer 0 at $0300): sectors in the order 0,2,4..,1,3,5.. so the next one is still ahead
; of the head; up to 5 tries a sector; per sector at $0601+3s: job result (1 = ok; 5 = 23 READ ERROR ...),
; s1 = sum of bytes, s2 = sum of the running s1 (both mod 256); at $0600 the track, written last. The disk ID the headers are matched against is the one "I0" reads.

RES     = $2000
SETLFS  = $ffba
SETNAM  = $ffbd
OPEN    = $ffc0
CLOSE   = $ffc3
CHKIN   = $ffc6
CHKOUT  = $ffc9
CLRCHN  = $ffcc
CHRIN   = $ffcf
CHROUT  = $ffd2
READST  = $ffb7
ptr     = $fb                   ; free zero page (BASIC's spare bytes)
trk     = $fd
DTRK    = $05fc                 ; drive: track, sector count, sector, tries, then the tag at $0600
DNSEC   = $05fd
DSEC    = $05fe
DTRY    = $05ff
DTAG    = $0600                 ; the drive code puts the track here when it has read it all

        .word $0801
        .org $0801
        .word bnext, 2026
        .byte $9e, "2061", 0
bnext:  .word 0
        tsx
        stx sp0
        lda #0
        sta RES
        sta RES+1
        sta RES+2
        sta RES+3
        lda #<(RES+16)
        sta ptr
        lda #>(RES+16)
        sta ptr+1
        lda #15
        ldx #8
        ldy #15
        jsr SETLFS
        lda #2
        ldx #<cmdi
        ldy #>cmdi
        jsr SETNAM
        jsr OPEN
        bcc :+
        jmp kerr
:       jsr READST
        beq :+
        jmp sterr
:
        lda #0                  ; drive code: M-W in chunks of 32
        sta off
mw:     jsr cmdout
        ldx #0
:       lda mwc,x
        jsr CHROUT
        inx
        cpx #3
        bne :-
        lda off
        clc
        adc #<drv
        jsr CHROUT
        lda #>drv
        jsr CHROUT
        lda #32
        jsr CHROUT
        ldy #32
        ldx off
:       lda drvsrc,x
        jsr CHROUT
        inx
        dey
        bne :-
        stx off
        jsr CLRCHN
        lda off
        cmp #DRVLEN
        bcc mw
        lda #1
        sta trk
track:  sta RES+3
        jsr cmdout
        ldx #0
:       lda mwt,x
        jsr CHROUT
        inx
        cpx #6
        bne :-
        lda trk
        jsr CHROUT
        jsr nsec
        jsr CHROUT
        lda #0                  ; sector, tries, and the tag cleared: a stale tag cannot match
        jsr CHROUT
        jsr CHROUT
        jsr CHROUT
        jsr CLRCHN
        jsr cmdout
        ldx #0
:       lda mex,x
        jsr CHROUT
        inx
        cpx #5
        bne :-
        jsr CLRCHN
        jsr cmdout
        ldx #0
:       lda mrd,x
        jsr CHROUT
        inx
        cpx #5
        bne :-
        jsr nsec
        sta cnt
        asl
        adc cnt                 ; 3 bytes a sector (no carry: at most 63)
        sta cnt
        adc #1                  ; and the tag first
        jsr CHROUT
        jsr CLRCHN
        ldx #15
        jsr CHKIN
        bcc :+
        jmp kerr
:
        jsr CHRIN               ; the tag: this track, or the drive code did not run for it
        cmp trk
        beq :+
        lda #$40
        jmp kerr
:       ldy #0
:       jsr CHRIN
        sta (ptr),y
        iny
        cpy cnt
        bne :-
        jsr CLRCHN
        jsr READST
        and #$83                ; timeouts, device not present
        beq :+
        jmp sterr
:
        tya
        clc
        adc ptr
        sta ptr
        bcc :+
        inc ptr+1
:       inc trk
        lda trk
        cmp #36
        beq :+
        jmp track
:
        lda #0
        beq done
sterr:  ora #$80
        .byte $2c
kerr:   ora #0                  ; KERNAL error in A (carry set)
done:   ldx sp0
        txs
        sta RES+2
        jsr CLRCHN
        lda #15
        jsr CLOSE
        lda #'F'
        sta RES+1
        lda #'P'
        sta RES                 ; last: the host trusts nothing before it
        ldx #0
:       lda msg,x
        beq :+
        jsr CHROUT
        inx
        bne :-
:       rts

cmdout: ldx #15                 ; a KERNAL error ends the run (kerr resets the stack)
        jsr CHKOUT
        bcs kerr
        rts

nsec:   lda trk                 ; -> A = sectors on track trk
        cmp #18
        bcc s21
        cmp #25
        bcc s19
        cmp #31
        bcc s18
        lda #17
        rts
s21:    lda #21
        rts
s19:    lda #19
        rts
s18:    lda #18
        rts

cmdi:   .byte "I0"
mwc:
mwt:    .byte "M-W", <DTRK, >DTRK, 5
mex:    .byte "M-E", <drv, >drv
mrd:    .byte "M-R", $00, $06
msg:    .byte 13, "PREFLIGHT DONE", 13, 0
off:    .byte 0
sp0:    .byte 0
cnt:    .byte 0

drvsrc:
        .org $0500
drv:    lda #0
        sta DSEC
sl:     lda #5
        sta DTRY
try:    lda DTRK
        sta $06
        lda DSEC
        sta $07
        lda #$80
        sta $00
w:      lda $00
        bmi w
        cmp #1
        beq ok
        dec DTRY
        bne try
ok:     pha
        lda DSEC
        asl
        adc DSEC
        tax
        pla
        sta $0601,x             ; job result, then Fletcher-style sums: s1 += b, s2 += s1 (mod 256)
        lda #0
        sta $0602,x
        sta $0603,x
        tay
sum:    lda $0300,y
        clc
        adc $0602,x
        sta $0602,x
        clc
        adc $0603,x
        sta $0603,x
        iny
        bne sum
        inc DSEC
        inc DSEC
        lda DSEC
        cmp DNSEC
        bcc sl
        lsr                     ; past the end: even pass -> start the odd one, odd pass -> done
        bcs fin
        lda #1
        sta DSEC
        bne sl
fin:    lda DTRK
        sta DTAG
        rts
drvend:
DRVLEN  = drvend - drv
        .assert DRVLEN <= 128, error, "drive code over 4 M-W chunks"
        .assert DTRK >= drvend, error, "drive code runs into its variables"

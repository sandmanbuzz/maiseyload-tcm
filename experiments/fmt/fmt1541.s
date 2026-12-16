; fmt1541: format one 1541 track, run by the drive's own DOS as job $E0 on buffer 0 (docs/design/fast-format.md).
; The host M-Ws this at $0300, the new disk ID to ID1/ID2, then per track: job track at $06, job code $E0 at $00.
; The DOS has stepped the head and set $22 (E1); we are inside its IRQ (I set), so nothing preempts us.
; Out: JMP $F969 with A = 1 ok, 3 no sync, 6 verify failed, 8 write protected.
; Track layout (the DOS's): sync 5, header 10 (GCR), gap 9 of $55, sync 5, data block 325 (the empty sector image
; $07 $4B 255x$01 $4A 0 0), tail gap. One write session: E bytes of $55 (more than a revolution at 285 rpm: every old
; sync is gone), then the n sectors; the rest of the ring stays $55. Then one read pass compares every header
; and every data block raw against what was built (ws = wait for sync with a timeout).
; Drive RAM: $0300 code, $0600 headers (10 per sector), $06E0 variables. No ROM routine is called but $F969.

VIA2 = $1c00
DATA = $1c01
DDRA = $1c03
PCR  = $1c0c
EXIT = $f969
HDR  = $0600
ID1  = $06e0
ID2  = $06e1
TR   = $06e2
NS   = $06e3
TAIL = $06e4
EC   = $06e5            ; 16 bit: erase bytes
CNT  = $06e7
HP   = $06e8
SCT  = $06e9
T0   = $06ea            ; four raw bytes to encode
GB  = $06ee            ; five GCR bytes; the constant half of the header (ID2 ID1 $0F $0F) follows at GB+5
CC   = $06f8
DZ   = $06f9            ; this track's density bits
H18  = $06d8            ; the first five GCR bytes of 18/0's header, put here by the host after track 18

; phase (fmt/skew): the host formats track 18 first and gives tracks 17 and 19 the stepper direction to 18 (1, $ff)
; in the job's sector byte ($07); those tracks put their sector 0 header PHD ms after the end of 18/1's data block,
; the loader's cold step from the directory. From the end of the 18/0 header's fifth GCR byte, the end of 18/1's
; data block (two slots on, track 18 is interleaved) is 1086 bytes at 28 us (30.41 ms), and the erase start to our
; sector 0 header is 8085 bytes at 26 us (7505 at 28 on 19): 210.2 ms. So the erase starts PHD+20.21 ms (mod a
; 200 ms turn) after it; two half steps (12.84 ms) and dly units of 1.284 ms make it up. The byte counts are disk
; time but the wait is CPU time, so the phase moves about 1.2 ms per 1% of rpm (VICE: PHD 100 gave 99.7 ms at
; 297 rpm, 102.0 at 303). PHD=0: no phase.
.ifndef PHD
PHD  = 110
.endif
PWU  = (PHD * 1000 + 7368 + 642) / 1284


        .org $0300
start:  lda VIA2
        and #$10
        bne ok
        lda #8                  ; write protected
        jmp EXIT
ok:     lda $06
        sta TR
        ldx #3                  ; zone: 3 = tracks 1-17 (26 cycles a byte)
        cmp #18
        bcc zd
        dex
        cmp #25
        bcc zd
        dex
        cmp #31
        bcc zd
        dex
zd:     lda nt,x
        sta NS
        lda tl,x
        sta TAIL
        lda elo,x
        sta EC
        lda ehi,x
        sta EC+1
        txa
        asl
        asl
        asl
        asl
        asl
        sta DZ
        jsr sdz                 ; density
; headers: sector s: $08, s^track^id2^id1, s, track | id2, id1, $0F, $0F
        lda ID2
        sta T0
        lda ID1
        sta T0+1
        lda #$0f
        sta T0+2
        sta T0+3
        jsr enc
        ldx #4
c0:     lda GB,x
        sta GB+5,x             ; GB+5..9: the constant half
        dex
        bpl c0
        ldx #0
        stx SCT
        stx HP
hl:     lda #8
        sta T0
        lda SCT                 ; track 18 is interleaved 2 (slots 0 10 1 11 ...): 18/1 two slots after 18/0, so
        ldx TR                  ; the loader's one-pass 18/0 + 18/1 read catches 18/1 instead of losing a turn
        cpx #18
        bne hs
        lsr
        bcc hs
        adc #9                  ; odd slot i: 10 + i/2 (carry set)
hs:     sta T0+2
        eor TR
        eor ID1
        eor ID2
        sta T0+1
        lda TR
        sta T0+3
        jsr enc                 ; GB..GB+4 = first half; GB+5.. is the constant half
        ldx HP
        ldy #0
c1:     lda GB,y
        sta HDR,x
        inx
        iny
        cpy #10
        bne c1
        stx HP
        inc SCT
        lda SCT
        cmp NS
        bcc hl
.if PHD
        lda $07
        beq wr
        jsr st2                 ; to track 18, its density (zone 2); x = 0 after dly
        stx CNT                 ; at most 256 syncs, then no phase
        lda VIA2
        and #$9f
        ora #$40
        sta VIA2
pn:     dec CNT
        beq pk
pf:     jsr ws
        ldx #0
p1:     bvc p1
        clv
        lda DATA
        cmp H18,x
        bne pn
        inx
        cpx #5
        bne p1
pk:     lda $07                 ; back to our track and density, then wait out the phase
        eor #$fe
        sta $07
        jsr st2
        stx $07                 ; 0 again: a sync timeout from here on is a plain error (ws)
        jsr sdz
  .if PWU < 20
        ldy #PWU + 156
  .else
        ldy #PWU
  .endif
        jsr dly
wr:
.endif
; the write session
        lda PCR
        and #$1f
        ora #$c0
        sta PCR
        lda #$ff
        sta DDRA
        lda #$55
        sta DATA
        ldx EC
        ldy EC+1
el:     bvc el
        clv
        dex
        bne el
        dey
        bpl el
        lda NS
        sta CNT
        ldx #0
        stx HP
sl:     lda #$ff
        sta DATA
        ldx #5
s1:     bvc s1
        clv
        dex
        bne s1
        ldx #10
        ldy HP
s2:     bvc s2
        clv
        lda HDR,y
        sta DATA
        iny
        dex
        bne s2
        sty HP
        ldx #9
s3:     bvc s3
        clv
        lda #$55
        sta DATA
        dex
        bne s3
        lda #$ff
        ldx #5
s4:     bvc s4
        clv
        sta DATA
        dex
        bne s4
        ldx #0
w0:     bvc w0
        clv
        lda gt,x
        sta DATA
        inx
        cpx #5
        bne w0
        ldy #63
w1:     ldx #5
w2:     bvc w2
        clv
        lda gt,x
        sta DATA
        inx
        cpx #10
        bne w2
        dey
        bne w1
w3:     bvc w3
        clv
        lda gt,x
        .ifdef FAULT
        eor #1                  ; lab negative control: write one byte wrong so the verify must fail
        .endif
        sta DATA
        inx
        cpx #15
        bne w3
        lda #$55
        ldx TAIL
s6:     bvc s6
        clv
        sta DATA
        dex
        bne s6
        dec CNT
        beq sd
        jmp sl
sd:
        bvc *
        clv
        bvc *
        clv
        lda PCR
        ora #$e0
        sta PCR
        lda #0
        sta DDRA
; verify
        lda NS
        sta CNT
        ldx #0
        stx HP
vl:     jsr ws
        ldx #10
        ldy HP
v1:     bvc v1
        clv
        lda DATA
        cmp HDR,y
        bne badh
        iny
        dex
        bne v1
        sty HP
        jsr ws
        ldx #0
r0:     bvc r0
        clv
        lda DATA
        cmp gt,x
        bne bad
        inx
        cpx #5
        bne r0
        ldy #63
r1:     ldx #5
r2:     bvc r2
        clv
        lda DATA
        cmp gt,x
        bne bad
        inx
        cpx #10
        bne r2
        dey
        bne r1
r3:     bvc r3
        clv
        lda DATA
        cmp gt,x
        bne bad
        inx
        cpx #15
        bne r3
        dec CNT
        bne vl
        lda TR                  ; echo the track into $07: the host trusts a done only with its own track here
        sta $07
        lda #1
        jmp EXIT
badh:   lda #1                  ; why it failed, for the host's M-R of CNT..: header (1) or data (0), the byte count x, y
        .byte $2c
bad:    lda #0
        sta T0+2
        stx T0
        sty T0+1
        lda #6
        jmp EXIT
nosync: lda #3
        jmp EXIT

ws:     ldy #0                  ; wait for a sync mark, 65k tries, about 0.4 s
        ldx #0
q1:     bit VIA2
        bpl q2
        dey
        bne q1
        dex
        bne q1
        pla                     ; drop the return address; EXIT restores the stack from $49 anyway
        pla
.if PHD
        lda $07                 ; nonzero: in the phase search on track 18; give up the phase, go back, format
        beq nosync
        jmp pk
.else
        jmp nosync
.endif
q2:     lda DATA
        clv
        rts

sdz:    lda VIA2
        and #$9f
        ora DZ
        sta VIA2
        rts
.if PHD
st2:    jsr st1                 ; two half steps toward $07 (1 or $ff), 6.4 ms each
st1:    lda VIA2                ; bits 0-1 become (bits 0-1 + dir) & 3, the rest stays
        clc
        adc $07
        eor VIA2
        and #3
        eor VIA2
        sta VIA2
        ldy #5
dly:    ldx #0                  ; y units of 1284 cycles
d1:     dex
        bne d1
        dey
        bne d1
        rts
.endif

; four bytes T0..T3 -> five GCR bytes GB..GB+4: the eight nibbles' 5-bit codes shifted in from the right
enc:    ldy #0
e1:     lda T0,y
        lsr
        lsr
        lsr
        lsr
        jsr nib
        lda T0,y
        and #$0f
        jsr nib
        iny
        cpy #4
        bne e1
        rts
nib:    tax
        lda nibt,x
        asl
        asl
        asl
        sta CC
        ldx #5
e2:     asl CC
        rol GB+4
        rol GB+3
        rol GB+2
        rol GB+1
        rol GB
        dex
        bne e2
        rts

; the data block image: first group, the repeated group (63 times), last group
gt:     .byte $55,$dd,$b5,$2d,$4b, $52,$d4,$b5,$2d,$4b, $52,$dd,$a5,$29,$4a
nibt:   .byte $0a,$0b,$12,$13,$0e,$0f,$16,$17,$09,$19,$1a,$1b,$0d,$1d,$1e,$15
nt:     .byte 17,18,19,21       ; sectors, by zone 0..3
tl:     .byte 9,11,17,8         ; tail gap after each data block
elo:    .byte <6570,<7000,<7500,<8080   ; erase length: 1.05 revolutions
ehi:    .byte >6570,>7000,>7500,>8080

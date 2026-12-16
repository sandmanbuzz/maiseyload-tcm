; typer.s: the release disk's README reader (tools/reldisk.py typer_prg). LOAD"README",8 and RUN: it shows
; README TEXT (a SEQ file on the device it was loaded from) 24 lines a page, each page at once, the next
; read while this one is on screen; a key turns the page, RUN/STOP leaves. The last page has no prompt and
; stays until RUN/STOP (owner, 2026-12-16: a key there is not leave to go). Leaving sets the stock font,
; colours and case switch and clears the screen, like RUN/STOP-RESTORE, then READY. KERNAL calls only, so
; it runs with the hook installed or not; on its way out, on a 1541 only, an M-R and an M-W (LOAD"*" is
; the first file again).
; Ours, public domain. Its font is Hoshi (release/hoshi.png, CC0; docs/design/release.md),
; the lower/upper set copied to $3000 with its reverse at $3400.
CHROUT  = $ffd2
CHRIN   = $ffcf
GETIN   = $ffe4
SETNAM  = $ffbd
SETLFS  = $ffba
OPEN    = $ffc0
CLOSE   = $ffc3
CHKIN   = $ffc6
CLRCHN  = $ffcc
READST  = $ffb7
STOP    = $ffe1
LF      = 2
CHARS   = $3000
ROWS    = 24                    ; lines a page; the prompt takes the 25th row
BUF     = $4000                 ; a page read ahead (above the font at $3000-$3BFF); its low byte 0
BUFN    = $1000                 ; at most, if a page is not ROWS lines
PTR     = $fb                   ; free zero page

        .org $07ff
        .word $0801
        .word bl1, 10
        .byte $9e, "2061", 0
bl1:    .word 0
        ldx #0
c0:     .repeat 4, i
        lda font+i*256,x
        sta CHARS+i*256,x
        eor #$ff
        sta CHARS+$400+i*256,x
        .endrep
        inx
        bne c0
        stx $d020               ; black border and background, light grey text
        stx $d021
        lda #15
        sta $0286
        lda #$1c                ; screen $0400, characters $3000
        sta $d018
t0:     lda hello,x             ; clear, the case switch locked
        jsr CHROUT
        inx
        cpx #hello_n
        bne t0
        lda #fn_n
        ldx #<fn
        ldy #>fn
        jsr SETNAM
        ldx $ba                 ; the device we came from (LOAD"README",8: 8); 8 if none
        cpx #8
        bcs t1
        ldx #8
t1:     stx dev
        lda #LF
        ldy #LF
        jsr SETLFS
        jsr OPEN
        bcs out
        ldx #LF
        jsr CHKIN
        bcs out
        jsr fill                ; the first page
        bcs out
pg:     jsr CLRCHN              ; the page at once (owner, 2026-12-16: a typer at the bus's speed looks like
        jsr p0b                 ; a fast thing failing); the next is read while this one is read
sh:     lda (PTR),y             ; (CHROUT keeps Y)
        beq s2
        jsr CHROUT
        iny
        bne sh
        inc PTR+1
        bne sh
s2:     bit st
        bvs end                 ; the last page: no prompt for a page that is not there
        ldx #0
p0:     lda more,x
        jsr CHROUT
        inx
        cpx #more_n
        bne p0
        lda #0
        sta $c6                 ; a key from before the prompt does not turn the page; one during the read does
        ldx #LF
        jsr CHKIN
        bcs out
        jsr fill                ; the next page, read under the prompt
        bcs out
        jsr CLRCHN              ; GETIN reads the keyboard only with the file not the input
p1:     jsr STOP
        beq out
        jsr GETIN
        beq p1
        lda #$93
        jsr CHROUT
        jmp pg
end:    jsr STOP                ; the last page stays, no prompt, until RUN/STOP
        bne end
out:    jsr CLRCHN
        lda #$15                ; the stock font, colours and case switch (owner, 2026-12-16: stock)
        sta $d018
        lda #6
        sta $d021
        lda #14
        sta $d020
        sta $0286
        lda #0
        sta $0291
        sta $d4                 ; quote, reverse and insert off: RUN/STOP inside LOAD"..." still clears
        sta $c7
        sta $d8
        lda #$93                ; a clear screen in the colours we found
        jsr CHROUT
o1:     jsr STOP                ; RUN/STOP let go first: BASIC would see it held and print BREAK
        beq o1
        lda #LF
        jsr CLOSE
        lda #mrd_n              ; a 1541 (release/stage.s's check: its ROM at $D586) forgets README as the
        ldx #<mrd               ; last file loaded, so LOAD"*" is the first file again; other drives are
        ldy #>mrd               ; left alone
        jsr c15
        bcs x9
        ldx #15
        jsr CHKIN
        bcs x9
        ldx #0
x0:     stx row
        jsr CHRIN
        ldx row
        cmp sig,x
        bne x9
        inx
        cpx #3
        bne x0
        jsr CLRCHN
        lda #15
        jsr CLOSE
        lda #mwr_n
        ldx #<mwr
        ldy #>mwr
        jsr c15
x9:     jsr CLRCHN
        lda #15
        jsr CLOSE
        lda #0
        sta $c6                 ; keys pressed while it typed or closed are not typed at READY
        rts
; c15: the command channel opened with the command at YX, A bytes
c15:    jsr SETNAM
        lda #15
        ldx dev
        tay
        jsr SETLFS
        jmp OPEN
; fill: ROWS lines (or to EOF, or BUFN bytes) from the file into BUF, a 0 after them (C: RUN/STOP or an error)
fill:   jsr p0b
        lda #ROWS
        sta row
f0:     jsr CHRIN
        tax
        jsr READST
        sta st
        and #$bf                ; anything but EOF: an error, the byte is not text
        bne f9
        txa
        ldy #0
        sta (PTR),y
        inc PTR
        bne f1
        inc PTR+1
f1:     jsr STOP
        beq f9
        bit st
        bvs f2                  ; EOF came with that byte
        lda PTR+1
        cmp #>(BUF+BUFN)
        bcs f2
        cpx #$0d
        bne f0
        dec row
        bne f0
f2:     lda #0                  ; the end: text has no 0
        tay
        sta (PTR),y
        clc
        rts
f9:     sec
        rts
p0b:    ldy #0                  ; PTR at BUF, Y 0
        sty PTR
        lda #>BUF
        sta PTR+1
        rts

hello:  .byte $93, $08
hello_n = * - hello
more:   .byte $12, " any key: more  run/stop: out ", $92   ; ASCII lower case: PETSCII capitals
more_n  = * - more
fn:     .byte "README TEXT,S,R"
fn_n    = * - fn
mrd:    .byte "M-R", $86, $d5, 3
mrd_n   = * - mrd
sig:    .byte $a9, $80, $d0     ; ldboot.SIG: stock 1541, 1541-II, JiffyDOS 1541-II
mwr:    .byte "M-W", $7e, 0, 1, 0   ; the DOS's last-LOAD track ($7E, 0 from power-on; set by a SA 0/1 open
mwr_n   = * - mwr               ; at $D9EF): 0, "*" the first file. I does not clear it
dev:    .byte 8
row:    .byte 0
st:     .byte 0
font:   .incbin "hoshi.chr"        ; sfont.charset(release/hoshi.png); tools/test_reldisk.py checks it

; FORMAT: fast disk formatter, a PRG for a stock KERNAL (docs/design/fast-format.md). No fast wire: it talks to the
; drive's command channel (open 15) with M-W / M-R and the drive's own job queue. 1541: uploads fmt1541 (the track
; formatter) and has the drive run it track by track, then the DOS's quick N0:name writes BAM and directory.
; Usage: LOAD"FORMAT",8 : RUN. It asks device, name, ID, and a Y/N before it erases anything. A blank ID is the DOS's
; quick format (name only; the disk must have been formatted before).

CHROUT = $ffd2
CHRIN  = $ffcf
GETIN  = $ffe4
STOP   = $ffe1
SETLFS = $ffba
SETNAM = $ffbd
OPEN   = $ffc0
CLOSE  = $ffc3
CHKIN  = $ffc6
CHKOUT = $ffc9
CLRCHN = $ffcc
PLOT   = $fff0
RDTIM  = $ffde
ptr    = $fb            ; string / data pointers (stock free zero page)
ptr2   = $fd

        .segment "LOADADDR"
        .word $0801
        .segment "BASIC"
        .word nextl, 10
        .byte $9e, "2061", 0
nextl:  .word 0
        .segment "CODE"

start:  lda #$93
        jsr CHROUT
        lda #<s_title
        ldy #>s_title
        jsr puts
; device
        lda #<s_dev
        ldy #>s_dev
        jsr ask
        lda #8
        ldx blen
        beq dv2
        lda #0
        ldx #0
dv1:    sta ptr2                ; a = a*10 + digit
        asl
        asl
        adc ptr2
        asl
        sta ptr2
        lda buf,x
        and #$0f
        clc
        adc ptr2
        inx
        cpx blen
        bcc dv1
dv2:    sta dev
        cmp #8
        bcc dvbad               ; 8..30 only
        cmp #31
        bcc dv3
dvbad:  jmp start
dv3:
; name
        lda #<s_name
        ldy #>s_name
        jsr ask
        lda blen
        beq start               ; a name is required: ask again from the top
        sta nlen
        ldx #15
nm1:    lda buf,x
        sta name,x
        dex
        bpl nm1
; id
        lda #<s_id
        ldy #>s_id
        jsr ask
        lda blen
        sta ilen
        beq ig
        cmp #2
        bne start               ; two characters or none
        lda buf
        sta id1
        lda buf+1
        sta id2
; confirm
ig:     lda #<s_erase
        ldy #>s_erase
        jsr puts
        lda dev
        jsr dec2
        lda #<s_yn
        ldy #>s_yn
        jsr puts
cf:     jsr GETIN
        cmp #'N'
        bne cf0
        jmp quit
cf0:
        cmp #'Y'
        bne cf
        lda #13
        jsr CHROUT
; probe the drive: UI answers with its DOS name (the same on 1541, 1541-II, JiffyDOS; 1581 differs)
        jsr open15
        bcc op1
        jmp nodrv
op1:    lda #<c_ui
        sta ptr
        lda #>c_ui
        sta ptr+1
        lda #2
        jsr send
        jsr rdline
        ldx #0
pr1:    lda buf,x
        cmp #'1'
        bne pr2
        lda buf+1,x
        cmp #'5'
        bne pr2
        lda buf+2,x
        cmp #'4'
        beq is41
        cmp #'8'
        beq is81
pr2:    inx
        cpx #40
        bcc pr1
nodrv:  lda #<s_nodrv
        ldy #>s_nodrv
        jsr puts
        jmp quit
is81:   lda #<s_n81
        ldy #>s_n81
        jsr puts
        jmp quit
is41:   lda ilen
        bne full                ; blank ID: quick, no tracks
        jmp bam
full:
        lda #<s_up
        ldy #>s_up
        jsr puts
        jsr upload
        lda #$e0                ; the ID, for the drive code
        sta maddr
        lda #$06
        sta maddr+1
        lda #<id1
        sta ptr2
        lda #>id1
        sta ptr2+1
        lda #2
        jsr mw
        lda #<s_trk
        ldy #>s_trk
        jsr puts
        sec
        jsr PLOT
        stx prow
        sty pcol
        lda #1                  ; bump: the DOS sets its current track (the job code of E1)
        ldx #$c0
        jsr job
        ldx #1
tk:     stx trk
        clc
        ldx prow
        ldy pcol
        jsr PLOT
        lda trk
        jsr dec2
        lda #1                  ; one retry per track: the verify is what keeps a marginal write from passing
        sta retry
tk0:    lda trk
        ldx #$e0
        jsr job
        cmp #1
        beq tk1
        dec retry
        bmi tke
        jmp tk0
tke:    jmp jerr
tk1:    jsr STOP
        bne tk2
        jmp stopd
tk2:
        ldx trk
        inx
        cpx #36
        bcc tk
; the DOS's own ID, then the quick N0: for BAM and directory
        lda #$12
        sta maddr
        lda #0
        sta maddr+1
        lda #<id1
        sta ptr2
        lda #>id1
        sta ptr2+1
        lda #2
        jsr mw
; seed track 18 sector 0 with a BAM stub (DOS version 'A', our ID) so the quick N0: accepts the disk
        lda #<bs1
        sta ptr2
        lda #>bs1
        sta ptr2+1
        lda #0
        sta maddr
        lda #3
        sta maddr+1
        lda #3
        jsr mw
        lda #$a2
        sta maddr
        lda #<id1
        sta ptr2
        lda #>id1
        sta ptr2+1
        lda #2
        jsr mw
        lda #18
        sta trk
        ldx #$90
        jsr job
        cmp #1
        beq bam
        jmp jerr
bam:    ldx #0
        lda #'N'
        sta buf
        lda #'0'
        sta buf+1
        lda #':'
        sta buf+2
        ldx #0
bm1:    lda name,x
        sta buf+3,x
        inx
        cpx nlen
        bcc bm1
        lda #<buf
        sta ptr
        lda #>buf
        sta ptr+1
        lda nlen
        clc
        adc #3
        jsr send
        jsr rdline
        lda #13
        jsr CHROUT
        lda buf
        cmp #'0'
        bne bad
        lda buf+1
        cmp #'0'
        bne bad
        lda #<s_done
        ldy #>s_done
        jsr puts
        jmp quit
bad:    lda #<s_err
        ldy #>s_err
        jsr puts
        lda #<buf
        ldy #>buf
        jsr puts
        jmp quit
jerr:   pha
        lda #13
        jsr CHROUT
        lda #<s_jerr
        ldy #>s_jerr
        jsr puts
        pla
        cmp #8
        bne je1
        lda #<s_wp
        ldy #>s_wp
        jsr puts
        jmp quit
je1:    pha
        jsr dec2
        lda #<s_ontrk
        ldy #>s_ontrk
        jsr puts
        lda trk
        jsr dec2
        pla
        cmp #6
        bne je2
        lda #$e7                ; verify failed: where (sectors left, header pointer, byte, y, header or data)
        sta maddr
        lda #6
        sta maddr+1
        jsr mr
        lda #' '
        jsr CHROUT
        ldx #0
je3:    lda rbuf,x
        jsr hex
        inx
        cpx #5
        bcc je3
        lda rbuf+5
        jsr hex
je2:    jmp quit
stopd:  lda #13
        jsr CHROUT
        lda #<s_stop
        ldy #>s_stop
        jsr puts
quit:   lda #13
        jsr CHROUT
        lda #15
        jsr CLOSE
        jsr CLRCHN
        rts

; ---- the drive side: upload and one job
upload: lda #<drv
        sta ptr2
        lda #>drv
        sta ptr2+1
        lda #0
        sta maddr
        lda #3
        sta maddr+1
        lda #<drvlen
        sta rem
        lda #>drvlen
        sta rem+1
up1:    lda #32
        ldx rem+1
        bne up2
        cmp rem
        bcc up2
        lda rem
up2:    sta mlen
        jsr mw0
        lda ptr2                ; advance data pointer, target address, remaining count
        clc
        adc mlen
        sta ptr2
        bcc up3
        inc ptr2+1
up3:    lda maddr
        clc
        adc mlen
        sta maddr
        bcc up4
        inc maddr+1
up4:    lda rem
        sec
        sbc mlen
        sta rem
        bcs up5
        dec rem+1
up5:    lda rem
        ora rem+1
        bne up1
        rts

job:    sta jt                  ; a = track, x = job code; returns the DOS status in a (1 = ok)
        stx jc
        lda #0                  ; sector: $ff for the formatter, which echoes its track over it
        cpx #$e0
        bne jq
        lda #$ff
jq:     sta jt+1
        lda #6
        sta maddr
        lda #0
        sta maddr+1
        lda #<jt
        sta ptr2
        lda #>jt
        sta ptr2+1
        lda #2
        jsr mw
        lda #0
        sta maddr
        lda #<jc
        sta ptr2
        lda #>jc
        sta ptr2+1
        lda #1
        jsr mw
        jsr RDTIM               ; no bus traffic while the job runs inside the drive's IRQ: wait 64 jiffies (a = low byte)
        sta jw
jw1:    jsr RDTIM
        sec
        sbc jw
        cmp #64
        bcc jw1
        ldy #200
jp1:    sty jw
        lda #0
        sta maddr
        sta maddr+1
        jsr mr
        ldy jw
        lda rbuf
        bpl jdone               ; the DOS replaces the job code by its status when it is through
        dey
        bne jp1
        lda #2                  ; never finished
        rts
jdone:  cmp #1
        bne jx
        ldx jc
        cpx #$e0
        bne jx
        lda rbuf+7              ; the drive code's echo
        cmp jt
        beq jok
        lda #2                  ; ok without our echo: not our code that ran
jx:     rts
jok:    lda #1
        rts

mw:     sta mlen
mw0:    ldx #15
        jsr CHKOUT
        lda #'M'
        jsr CHROUT
        lda #'-'
        jsr CHROUT
        lda #'W'
        jsr CHROUT
        lda maddr
        jsr CHROUT
        lda maddr+1
        jsr CHROUT
        lda mlen
        jsr CHROUT
        ldy #0
mw1:    lda (ptr2),y
        jsr CHROUT
        iny
        cpy mlen
        bne mw1
        jmp CLRCHN

mr:     ldx #15                 ; read the 8 drive bytes at maddr into rbuf
        jsr CHKOUT
        lda #'M'
        jsr CHROUT
        lda #'-'
        jsr CHROUT
        lda #'R'
        jsr CHROUT
        lda maddr
        jsr CHROUT
        lda maddr+1
        jsr CHROUT
        lda #8
        jsr CHROUT
        jsr CLRCHN
        ldx #15
        jsr CHKIN
        ldy #0
mr1:    jsr CHRIN
        sta rbuf,y
        iny
        cpy #8
        bne mr1
        jmp CLRCHN

open15: lda #15
        ldx dev
        ldy #15
        jsr SETLFS
        lda #0
        jsr SETNAM
        jmp OPEN

send:   sta mlen                ; ptr -> command, a = length
        ldx #15
        jsr CHKOUT
        ldy #0
sd1:    lda (ptr),y
        jsr CHROUT
        iny
        cpy mlen
        bne sd1
        jmp CLRCHN

rdline: ldx #15                 ; the command channel's answer, up to its CR, into buf
        jsr CHKIN
        ldy #0
rl1:    jsr CHRIN
        cmp #13
        beq rl2
        cpy #40
        bcs rl1
        sta buf,y
        iny
        bne rl1
rl2:    lda #0
        sta buf,y
        jmp CLRCHN

; ---- screen
puts:   sta ptr
        sty ptr+1
        ldy #0
pu1:    lda (ptr),y
        beq pu2
        jsr CHROUT
        iny
        bne pu1
pu2:    rts

ask:    jsr puts                ; prompt, then one line of input into buf, its length in blen
        ldy #0
as1:    jsr CHRIN
        cmp #13
        beq as2
        cpy #16
        bcs as1
        sta buf,y
        iny
        bne as1
as2:    sty blen
        lda #13
        jmp CHROUT

hex:    pha                     ; a as two hex digits and a space
        lsr
        lsr
        lsr
        lsr
        jsr hx1
        pla
        and #15
        jsr hx1
        lda #' '
        jmp CHROUT
hx1:    cmp #10
        bcc hx2
        adc #6
hx2:    adc #'0'
        jmp CHROUT

dec2:   ldx #'0'-1              ; a (0..99) as two digits
        sec
d21:    inx
        sbc #10
        bcs d21
        adc #10+'0'
        pha
        txa
        cmp #'0'
        bne d22
        lda #' '
d22:    jsr CHROUT
        pla
        jmp CHROUT

s_title: .byte "FAST FORMAT 1541", 13, 13, 0
s_dev:   .byte "DEVICE (8)? ", 0
s_name:  .byte "NAME? ", 0
s_id:    .byte "ID (BLANK: QUICK)? ", 0
s_erase: .byte "ERASE DRIVE ", 0
s_yn:    .byte "? (Y/N) ", 0
s_up:    .byte "SENDING DRIVE CODE", 13, 0
s_trk:   .byte "TRACK ", 0
s_done:  .byte "DONE", 0
s_err:   .byte "ERROR ", 0
s_jerr:  .byte "ERROR ", 0
s_ontrk: .byte " ON TRACK ", 0
s_wp:    .byte "DISK IS WRITE PROTECTED", 0
s_stop:  .byte "STOPPED", 0
s_nodrv: .byte "NO 1541 OR 1581 THERE", 0
s_n81:   .byte "1581: NOT YET", 0
c_ui:    .byte "UI"
bs1:    .byte $12, 1, $41

dev:    .byte 8
trk:    .byte 0
nlen:   .byte 0
ilen:   .byte 0
id1:    .byte 0
id2:    .byte 0
blen:   .byte 0
prow:   .byte 0
pcol:   .byte 0
maddr:  .word 0
mlen:   .byte 0
rem:    .word 0
jt:     .byte 0, 0
jc:     .byte 0
jw:     .byte 0
retry:  .byte 0
rbuf:   .res 8
name:   .res 16
buf:    .res 48

drv:
        .ifdef FAULT
        .incbin "../../build/fmt1541f.bin"
        .else
        .incbin "../../build/fmt1541.bin"
        .endif
drvlen = * - drv

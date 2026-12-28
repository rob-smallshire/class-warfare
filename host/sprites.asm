\ Class Warfare: tanks and bullets, drawn by the host on the B+'s shadow MODE 1 screen (MODE 129).
\
\ A tank is a hull and a turret, each turned to any of 64 angles a turn, independently, drawn in a 16 by 16 pixel
\ window. tools/tank-shapes.py makes the shapes, which the 32016 loads at &3000 in the host's main memory, free while
\ the shadow screen is shown: for each of two designs, 17 hull pictures and 17 turret pictures, a quarter turn, at a
\ bit a pixel; the other angles are the same pictures flipped. Before them go tables that spread a row of 8 pixels
\ into MODE 1's bytes, shifted 0 to 3 pixels for the tank's place in a byte. render paints a tank's hull, then its
\ turret over it, into BUF, at a bit a pixel, and spreads the rows in use into the tank's tile, 16 lines of 5 byte
\ columns, as two planes: the mask, ones where the tank is opaque, and the select, ones where it shows its ink rather
\ than its contrast.
\
\ The code is in two parts. Most of it runs at &8000 in the private RAM, where it reads the shapes in main memory;
\ what reads and writes the screen runs at &A000-&AFFF, the only part of the private RAM whose code reaches the shadow
\ screen while it is shown. All of it is called through the core with the private RAM paged in. The technique of
\ drawing is Don't Dither!'s (docs/architecture.md section 8 there): the screen under each tank saved before it is
\ drawn and put back before it moves, and each redraw delayed until the video beam won't reach it meanwhile.
\
\ A byte's colour is  contrast EOR ((contrast EOR ink) AND select), and it goes on the screen as
\ screen EOR ((screen EOR colour) AND mask). A restore puts back only the bits under the mask it was drawn with,
\ which the draw keeps, so that tanks that share a byte column don't disturb each other. Tanks mustn't overlap, opaque
\ pixel on opaque pixel: each is redrawn on its own.
\
\ Calls, through the core's OSWORD &E3 with ROMSEL &80, parameters from +5:
\   &8000 init: set up the User VIA's timer 2, and forget all tanks, as if none were drawn
\   &8003 tank: +5 the tank, 0 to 5, +6 its design, 0 or 1, +7 its ink byte and +8 its contrast byte (&00, &0F, &F0
\         or &FF for colours 0 to 3)
\   &8006 forget: as if no tank or bullet were drawn (after the screen is cleared)
\   &8009 checksum: +5 the first page and +6 the page after the last, of the screen; sends back the sum of their
\         bytes at +5 and +6
\   &800C targets: +5 the number of entries, 0 to 20, with bit 7 if they begin a new tick of the simulation, and bit
\         6 if the entries are for bullets, not tanks; then 6 bytes an entry:
\           +0  the tank or bullet, with bit 7 bit 8 of x, bit 6 to hide it, and bit 5 to put it there at once
\           +1  x, the left of the tank's 16-pixel window, or a bullet's left pixel, 0 to 300 (with bit 8 from +0)
\           +2  y, the top line of the window or the bullet, 0 to 240
\           +3  the hull's angle, 0 to 63, anticlockwise from east, or a bullet's colour, 0 to 3; with bit 7 to
\               hide it when it gets there
\           +4  the turret's angle, 0 to 63 (nothing, for a bullet)
\           +5  the number of fields to get there in, 1 to 255, or 0 for the number predicted
\         The tank moves from where it is now, in a straight line, by the same step each field, and its hull and
\         turret turn by the same step each field, the short way round. A tank's first target puts it there at once.
\   &800F field: called by the vertical sync event handler (panos-beeb-host's host/vsync.asm) with the private RAM
\         paged in; moves and redraws the tanks, with interrupts on
\   &8012 status: sends back +5 and +6 the fields counted, +7 fields skipped (now always 0), +8 frames missed
\         because the last frame's drawing was still going (or "overruns"), +9 and +10 the predicted fields
\         between ticks, in sixteenths, +11 the fields between the last two ticks, +12 how long the last frame's
\         work took and +13 the longest, in 256-microsecond units (78 to a field), +14 redraws left to the next
\         frame for want of time, +15 to +19 the MOS's clock, read at the same moment, in centiseconds
\   &8015 rate: +5 the fields a frame, 1 to 3: field moves and redraws the tanks at one vertical sync in that many,
\         stepping them that many steps. 2 by default: 25 frames a second.
\   &8018 fire: +5 the number of shots, 0 to 15, then 8 bytes a shot:
\           +0  the bullet, with bit 7 bit 8 of x
\           +1  x, +2 y, where it starts
\           +3  its colour, 0 to 3
\           +4 and +5, +6 and +7: its step each field in x and in y, in sixteenths of a pixel, signed
\         The bullet flies on by its step, without needing a target, until a target or hiding stops it, or it
\         leaves the area.
\   &801B area: +5 to +12 the area bullets fly in, in sixteenths of a pixel, two bytes each: left, top, right and
\         bottom (for the bullet's top left pixel). The whole screen to begin with.
\ Then at &801E the addresses of the tables line_lo and line_hi, each line's screen address, filled in by the 32016;
\ and at &8022 the number of tanks.
\
\ A frame starts no redraw within BUDGET_MARGIN units of the next frame's turn, so that it is done in time: what is
\ left is marked late, and goes first next frame. Under load, then, some tanks are redrawn every other frame.
\
\ Moving on its own. Once the vertical sync event calls field, the host moves each tank towards its target by a step
\ each field, in sixteenths of a pixel and of an angle, and redraws those whose place or angles changed, in order of
\ the lowest line each reaches, each when the beam is out of its way. A tank's picture is rendered into its tile only
\ when its angles or its shift in a byte changed, all before the redraws begin, so that each redraw is quick. The
\ host counts the fields between ticks, the target batches marked as beginning one, and keeps a running prediction of
\ the next: each interval moves it a quarter of the way. A target given 0 fields takes the prediction. Field runs with interrupts
\ on, so that the clock, keyboard and sound go on meanwhile; it saves the MOS's copy of the interrupted A (&FC), and
\ the zero page it uses, and won't run twice at once.
\
\ Bullets. There are BULLETS of them, moved towards their targets just as tanks are, but drawn as dots of 2 by 2
\ pixels. Each frame begins by taking every bullet off the screen, in the reverse of the order they were drawn, and
\ putting them back where they now are, in order. Then, before a tank is redrawn, the bullets over its old or new
\ place are lifted off the same way, and put back after; so the screen a tank saves and restores never has a bullet
\ in it. (A bullet that overlaps only one that is lifted, not the tank, can leave a pixel or two wrong until it
\ moves.)
\
\ Zero page: &78 to &8F. The core's &70 to &75 are kept. Field saves and restores what it uses.

OSBYTE = &FFF4
OSWORD = &FFF1
USER_VIA_T2_LOW = &FE68
USER_VIA_T2_HIGH = &FE69
USER_VIA_ACR = &FE6B
USER_VIA_IER = &FE6E

SPRITES = 6                 \ the tanks
BULLETS = 44                \ 24 for the game's shells, 8 for the sparks of a hit, 12 for the Ministry's crosshair
BULLET_MAX_X = 318
BULLET_MAX_Y = 254
OBJECTS = SPRITES + BULLETS \ things that move: tanks 0 to 5, then bullets
TILE_ROWS = 16              \ a tank's window: 16 lines of 5 byte columns
TILE_COLS = 5
TAB_A = &3000               \ tools/tank-shapes.py's, in main memory: for each shift, a page of A, of B, of C
TAB_B = &3400
TAB_C = &3800
REV = &3C00                 \ a byte's pixels the other way round
POINTERS = &3D00            \ per design: 17 hull pictures', then 17 turret pictures'
STORED = 17
line_lo = &9E00             \ each line's screen address, filled in by the 32016
line_hi = &9F00
SYSTEM_VIA_IFR = &FE4D
SYSTEM_VIA_ORB = &FE40          \ the addressable latch, IC32: bit 0 the sound chip's write enable
SYSTEM_VIA_DDRA = &FE43
SYSTEM_VIA_ORA_NH = &FE4F       \ the slow bus, to the sound chip
MOS_A_COPY = &FC            \ where the MOS's interrupt handler keeps the interrupted A

\ Beam timing, as in Don't Dither!. MODE 1 has 312 lines a field, the visible 256 from line 0, and vertical sync at
\ line 272. Timer 2 of the User VIA, restarted at &FFFF just after vertical sync, falls by 256 in each 4 lines (64
\ microseconds a line), so its high byte counts 4-line units: 78 a field, with vertical sync at unit 68.
BEAM_FIELD_UNITS = 78
BEAM_VSYNC_UNIT = 68
BEAM_REDRAW_UNITS = 14      \ a restore and a draw, lifting any bullets: up to about 2,800 microseconds, 11 units, and some to spare
BUDGET_MARGIN = 18          \ none starts within this of the next redraw's turn: a redraw's most, as above, and bullets'

block = &70                 \ the core's: the parameter block
p = &78                     \ the screen address of a line of the tank, at its first byte column
col8 = &7A                  \ two bytes: the tank's first byte column times 8
line = &7C                  \ the next line to draw
contrast = &7D
xor = &7E
sprite = &7F
entry_y = &80               \ the next entry in the block
count = &81
flags = &82
top = &83                   \ the region to keep the beam out of, in units, then lines
bottom = &84
beam = &85
new_flags = &86             \ the entry being drawn
new_x = &87
new_y = &88
new_frame = &89             \ a target's hull angle, or a bullet's colour
sum = &89                   \ two bytes, for checksum (&89 and &8A)
tmp = &8A
new_turret = &8B            \ a target's turret angle
last = &8F                  \ the last tile row to draw or restore
\ bullets'
mask0 = &7D                 \ over contrast and xor: the pixels in the bullet's first byte and its second
mask1 = &7E
fill = &8A                  \ the bullet's colour in every pixel of a byte
lift_top = &8B              \ the lines and byte columns of a tank's redraw, for lifting the bullets in it
lift_bottom = &8C
lift_left = &8D
lift_right = &8E
ZP_FIRST = &78              \ what field saves
ZP_LAST = &8F
\ targets' working space, over the drawing's, which field keeps
target_x = &78              \ two bytes each: the target in sixteenths of a pixel
target_y = &7A
num = &7C                   \ two bytes: what is divided
den = &7E                   \ the fields to get there in
rem = &83
sign = &84
step_x_lo = &85
step_x_hi = &8A
step_y_lo = &87             \ over new_x and new_y, once target_x and target_y are made
step_y_hi = &88
\ sort's
sort_key = &87
sort_id = &88
\ render's, between sort and draw_list, keeping count
r_ptr = &78                 \ two bytes: the picture
r_shift = &7A
r_vflip = &7B
r_top = &7C                 \ the first and last rows in use
r_bottom = &7D
r_design = &7E
r_end = &7F                 \ where the picture's rows end, or the last row to spread
r_t0 = &80
r_t1 = &8F                  \ over last
r_spill = &83
r_base = &84                \ 0 for the hull's pictures, 17 for the turret's
r_hflip = &85
r_first = &86
r_rows = &87


ORG &8000

.entry
    JMP init                \ +0
    JMP tank                \ +3
    JMP forget              \ +6
    JMP checksum            \ +9
    JMP targets             \ +12
    JMP field               \ +15
    JMP status              \ +18
    JMP set_rate            \ +21
    JMP fire                \ +24
    JMP area                \ +27
    JMP scores              \ +30
    JMP clock               \ +33
    JMP put_picture         \ +36
    JMP sound               \ +39
    JMP text                \ +42
    EQUW line_lo, line_hi   \ +45
    EQUB SPRITES            \ +49

\ init: the timer, the tanks' colours, and forget.
.init
    JSR sound_init
    LDA #0
    STA hud_on
    LDX #5
.init_digits
    STA hud_digits, X
    DEX
    BPL init_digits
    LDA USER_VIA_ACR        \ ACR bit 5 clear: timer 2 counts clock cycles, one-shot
    AND #&DF
    STA USER_VIA_ACR
    LDA #&20                \ no interrupts from timer 2: only its count is read
    STA USER_VIA_IER
    LDX #SPRITES - 1
.init_loop
    LDA #&00
    STA sprite_contrast, X
    STA sprite_design, X
    STA tile_valid, X
    STA late, X
    LDA #&FF
    STA sprite_xor, X
    STA hud_health, X
    DEX
    BPL init_loop
    LDX #OBJECTS - 1
    LDA #0
.init_objects
    STA placed, X
    STA shown, X
    STA steps, X
    STA vanish, X
    STA fly, X
    DEX
    BPL init_objects
    LDX #7                  \ bullets fly anywhere on the screen, until told otherwise
.init_area
    LDA default_area, X
    STA area_left, X
    DEX
    BPL init_area
    LDA #0
    LDX #status_end - status_start - 1
.init_status
    STA status_start, X
    DEX
    BPL init_status
    LDA #4 * 16             \ until ticks are seen: 4 fields
    STA prediction
    LDA #2
    JSR rate_a
    \ and forget

.forget
    PHP
    SEI
    LDA #0
    LDX #SPRITES - 1
.forget_loop
    STA drawn, X
    DEX
    BPL forget_loop
    LDX #BULLETS - 1
.forget_bullets
    STA b_drawn, X
    STA b_lifted, X
    DEX
    BPL forget_bullets
    STA bullets_drawn
    STA bullets_lifted
    PLP
    RTS

\ tank: a tank's design and colours. Its picture is rendered again at its next redraw.
.tank
    LDY #5
    LDA (block), Y
    TAX
    INY
    PHP
    SEI
    LDA (block), Y          \ the design
    AND #1
    STA sprite_design, X
    INY
    LDA (block), Y          \ ink
    INY
    EOR (block), Y          \ EOR contrast
    STA sprite_xor, X
    LDA (block), Y
    STA sprite_contrast, X
    LDA #0
    STA tile_valid, X
    PLP
    RTS


\ targets: see the top.
.targets
    PHP                     \ interrupts on: OSWORD comes with them off, and dividing for 20 entries takes long
    CLI                     \ enough to lose clock ticks; each entry is stored with them off
    JSR targets_entries_all
    PLP
    RTS
.targets_entries_all
    LDY #5
    LDA (block), Y
    STA flags
    AND #&1F
    STA count
    LDA flags                   \ &20: bullets 32 and up, their ids less 32
    AND #&20
    STA target_bank
    BIT flags
    BPL targets_entries
    JSR measure_tick
.targets_entries
    LDA #6
    STA entry_y
.targets_next
    LDA count
    BNE targets_one
    RTS
.targets_one
    DEC count
    LDY entry_y
    LDA (block), Y
    STA new_flags
    AND #&1F                \ the id
    BIT flags
    BVC targets_sprite
    CLC
    ADC #SPRITES            \ a bullet
    ADC target_bank
.targets_sprite
    STA sprite
    INY
    LDA (block), Y
    STA new_x
    INY
    LDA (block), Y
    STA new_y
    INY
    LDA (block), Y
    STA new_frame           \ the hull's angle, or the colour
    INY
    LDA (block), Y
    STA new_turret
    INY
    LDA (block), Y
    STA den
    INY
    STY entry_y
    LDX sprite
    BIT new_flags
    BVC targets_show
    PHP                     \ hide it
    SEI
    LDA #0
    STA shown, X
    STA steps, X
    STA fly, X
    CPX #SPRITES
    BCS targets_hidden
    STA eng_moving, X           \ nor has a hidden tank an engine
.targets_hidden
    PLP
    JMP targets_next
.targets_show
    JSR sixteenths
    LDA den
    BNE targets_fields
    LDA prediction          \ 0 fields: (prediction + 8) / 16, at least 1
    CLC
    ADC #8
    STA num
    LDA prediction + 1
    ADC #0
    ASL A
    ASL A
    ASL A
    ASL A
    STA num + 1
    LDA num
    LSR A
    LSR A
    LSR A
    LSR A
    ORA num + 1
    BNE targets_predicted
    LDA #1
.targets_predicted
    STA den
.targets_fields
    LDA placed, X
    BEQ targets_to_jump
    LDA new_flags
    AND #&20
    BEQ targets_glide
.targets_to_jump
    JMP targets_jump
.targets_glide
    CPX #SPRITES            \ a tank's angles' steps, into hull_step and turret_step
    BCS targets_steps
    LDA new_frame
    JSR angle_step
    LDA num
    STA hull_step
    LDA num + 1
    STA hull_step + 1
    LDX sprite
    TXA
    CLC
    ADC #SPRITES
    TAX
    LDA new_turret
    JSR angle_step
    LDA num
    STA turret_step
    LDA num + 1
    STA turret_step + 1
    LDX sprite
.targets_steps
    PHP                     \ the step: (target - where it is) / fields
    SEI
    SEC
    LDA target_x
    SBC x16_lo, X
    STA num
    LDA target_x + 1
    SBC x16_hi, X
    STA num + 1
    PLP
    JSR signed_divide
    LDA num
    STA step_x_lo
    LDA num + 1
    STA step_x_hi
    LDX sprite
    PHP
    SEI
    SEC
    LDA target_y
    SBC y16_lo, X
    STA num
    LDA target_y + 1
    SBC y16_hi, X
    STA num + 1
    PLP
    JSR signed_divide
    LDX sprite
    PHP
    SEI
    LDA step_x_lo
    STA dx_lo, X
    LDA step_x_hi
    STA dx_hi, X
    LDA num
    STA dy_lo, X
    LDA num + 1
    STA dy_hi, X
    CPX #SPRITES
    BCS targets_stepped
    LDA hull_step
    STA da_lo, X
    LDA hull_step + 1
    STA da_hi, X
    LDA turret_step
    STA da_lo + SPRITES, X
    LDA turret_step + 1
    STA da_hi + SPRITES, X
    LDA dx_lo, X                \ whether it moves, for its engine: in place, or its hull's angle
    ORA dx_hi, X
    ORA dy_lo, X
    ORA dy_hi, X
    ORA hull_step
    ORA hull_step + 1
    STA eng_moving, X
.targets_stepped
    JSR targets_set
    LDA den
    STA steps, X
    PLP
    JMP targets_next
.targets_jump
    PHP
    SEI
    LDA target_x
    STA x16_lo, X
    LDA target_x + 1
    STA x16_hi, X
    LDA target_y
    STA y16_lo, X
    LDA target_y + 1
    STA y16_hi, X
    JSR targets_set
    CPX #SPRITES
    BCS targets_jumped
    LDA #0                      \ a jump isn't driving: no engine
    STA eng_moving, X
    JSR arrive_angles
.targets_jumped
    LDA #0
    STA steps, X
    PLP
    JMP targets_next

\ angle_step: num = the step each field, in sixteenths of an angle, from angle X (a tank's hull, or SPRITES on, its
\ turret) to angle A, 0 to 63, the short way round, in den fields. X kept.
.angle_step
    AND #63
    PHA
    ASL A                   \ num = A * 16
    ASL A
    ASL A
    ASL A
    STA num
    PLA
    LSR A
    LSR A
    LSR A
    LSR A
    STA num + 1
    PHP
    SEI
    SEC
    LDA num
    SBC a16_lo, X
    STA num
    LDA num + 1
    SBC a16_hi, X
    PLP
    AND #3                  \ modulo a turn, 1024, then from -512 to 511
    CMP #2
    BCC angle_step_forwards
    ORA #&FC
.angle_step_forwards
    STA num + 1
    JMP signed_divide

\ sixteenths: target_x and target_y = new_x (with bit 8 from bit 7 of new_flags) and new_y, times 16.
.sixteenths
    LDA new_x               \ target_x = x * 16, with bit 8 of x
    ASL A
    ASL A
    ASL A
    ASL A
    STA target_x
    LDA new_x
    LSR A
    LSR A
    LSR A
    LSR A
    BIT new_flags
    BPL sixteenths_x_high
    ORA #&10
.sixteenths_x_high
    STA target_x + 1
    LDA new_y               \ target_y = y * 16
    ASL A
    ASL A
    ASL A
    ASL A
    STA target_y
    LDA new_y
    LSR A
    LSR A
    LSR A
    LSR A
    STA target_y + 1
    RTS

\ fire: see the top.
.fire
    LDY #5
    LDA (block), Y
    STA count
    LDA #6
    STA entry_y
.fire_next
    LDA count
    BNE fire_one
    RTS
.fire_one
    DEC count
    LDY entry_y
    LDA (block), Y
    STA new_flags
    AND #&3F
    CLC
    ADC #SPRITES
    STA sprite
    INY
    LDA (block), Y
    STA new_x
    INY
    LDA (block), Y
    STA new_y
    INY
    LDA (block), Y
    STA new_frame           \ the colour
    JSR sixteenths          \ first: the steps are over new_x and new_y
    INY
    LDA (block), Y
    STA step_x_lo
    INY
    LDA (block), Y
    STA step_x_hi
    INY
    LDA (block), Y
    STA step_y_lo
    INY
    LDA (block), Y
    STA step_y_hi
    INY
    STY entry_y
    LDX sprite
    PHP
    SEI
    LDA target_x
    STA x16_lo, X
    LDA target_x + 1
    STA x16_hi, X
    LDA target_y
    STA y16_lo, X
    LDA target_y + 1
    STA y16_hi, X
    LDA step_x_lo
    STA dx_lo, X
    LDA step_x_hi
    STA dx_hi, X
    LDA step_y_lo
    STA dy_lo, X
    LDA step_y_hi
    STA dy_hi, X
    LDA new_frame
    AND #3
    STA picture, X
    LDA #1
    STA fly, X
    STA steps, X
    STA shown, X
    STA placed, X
    LDA #0
    STA vanish, X
    PLP
    JMP fire_next

\ area: see the top.
.area
    PHP
    SEI
    LDY #5
    LDX #0
.area_loop
    LDA (block), Y
    STA area_left, X
    INY
    INX
    CPX #8
    BNE area_loop
    PLP
    RTS

\ measure_tick: the fields since the last tick, into last_interval and the prediction.
.measure_tick
    LDA hud_on              \ the clock, if it changed
    BEQ measure_tick_timed
    JSR hud_clock
.measure_tick_timed
    PHP
    SEI
    LDA fields
    STA target_x
    LDA fields + 1
    STA target_x + 1
    PLP
    SEC
    LDA target_x
    SBC last_tick
    STA num
    LDA target_x + 1
    SBC last_tick + 1
    BEQ measure_short
    LDA #255
    STA num
.measure_short
    LDA target_x
    STA last_tick
    LDA target_x + 1
    STA last_tick + 1
    LDA ticks_seen
    BNE measure_update
    INC ticks_seen          \ the first tick: nothing to measure from
    RTS
.measure_update
    LDA num
    STA last_interval
    LDA #0                  \ target_y = the interval * 16
    STA target_y + 1
    LDA num
    ASL A
    ROL target_y + 1
    ASL A
    ROL target_y + 1
    ASL A
    ROL target_y + 1
    ASL A
    ROL target_y + 1
    STA target_y
    SEC                     \ prediction += (target_y - prediction) / 4
    LDA target_y
    SBC prediction
    STA num
    LDA target_y + 1
    SBC prediction + 1
    STA num + 1
    CMP #&80
    ROR num + 1
    ROR num
    LDA num + 1
    CMP #&80
    ROR num + 1
    ROR num
    CLC
    LDA prediction
    ADC num
    STA prediction
    LDA prediction + 1
    ADC num + 1
    STA prediction + 1
    RTS

\ signed_divide: num = num / den, num signed, den 1 to 255, rounded towards zero. Y corrupted.
.signed_divide
    LDA num + 1
    STA sign
    BPL signed_divide_positive
    JSR negate
.signed_divide_positive
    LDA #0
    STA rem
    LDY #16
    LDA num + 1             \ under 256: only 8 steps, the number moved up a byte
    BNE divide_loop
    LDA num
    BEQ divide_done         \ 0: 0
    STA num + 1
    LDA #0
    STA num
    LDY #8
.divide_loop
    ASL num
    ROL num + 1
    ROL rem
    BCS divide_subtract     \ rem passed 255: it is certainly at least den
    LDA rem
    CMP den
    BCC divide_next
.divide_subtract
    LDA rem
    SBC den                 \ carry is set on both ways here
    STA rem
    INC num
.divide_next
    DEY
    BNE divide_loop
    LDA sign
    BPL divide_done
.negate
    SEC
    LDA #0
    SBC num
    STA num
    LDA #0
    SBC num + 1
    STA num + 1
.divide_done
    RTS

\ set_rate: see the top.
.set_rate
    LDY #5
    LDA (block), Y
.rate_a
    PHP
    SEI
    STA rate
    TAX
    LDA #0                  \ budget = rate * 78 - BUDGET_MARGIN
.rate_budget
    CLC
    ADC #BEAM_FIELD_UNITS
    DEX
    BNE rate_budget
    SEC
    SBC #BUDGET_MARGIN
    STA budget
    PLP
    RTS

.status
    PHP
    SEI
    LDY #5
    LDX #0
.status_loop
    LDA status_start, X
    STA (block), Y
    INY
    INX
    CPX #status_end - status_start
    BNE status_loop
    TYA                     \ and the MOS's clock, at the same moment, after them
    CLC
    ADC block
    TAX
    LDA block + 1
    ADC #0
    TAY
    LDA #1
    JSR OSWORD
    PLP
    RTS


\ targets_set: object X's target, picture (a tank's angles, or a bullet's colour), and shown
.targets_set
    LDA target_x
    STA tx_lo, X
    LDA target_x + 1
    STA tx_hi, X
    LDA target_y
    STA ty_lo, X
    LDA target_y + 1
    STA ty_hi, X
    LDA #0                  \ a target ends flying
    STA fly, X
    LDA new_frame
    AND #&7F
    STA picture, X
    LDA new_frame
    AND #&80
    STA vanish, X
    LDA #1
    STA shown, X
    STA placed, X
    CPX #SPRITES
    BCS targets_set_done
    LDA new_frame
    AND #63
    STA ta, X
    LDA new_turret
    AND #63
    STA ta + SPRITES, X
.targets_set_done
    RTS

\ arrive_angles: tank X's hull and turret at their targets' angles exactly
.arrive_angles
    LDA ta, X
    JSR arrive_one
    STA a16_lo, X
    TYA
    STA a16_hi, X
    LDA ta + SPRITES, X
    JSR arrive_one
    STA a16_lo + SPRITES, X
    TYA
    STA a16_hi + SPRITES, X
    RTS
.arrive_one                 \ A * 16: low byte in A, high in Y
    PHA
    LSR A
    LSR A
    LSR A
    LSR A
    TAY
    PLA
    ASL A
    ASL A
    ASL A
    ASL A
    RTS

\ field: see the top. Called with interrupts off, in the vertical sync interrupt, just after sync.
.field
    INC fields
    BNE field_counted
    INC fields + 1
.field_counted
    LDA hud_on
    BEQ field_clocked
    JSR clock_field
.field_clocked
    JSR sound_field
    INC owed                \ a step for each field, drawn or not
    INC since_frame
    LDA since_frame
    CMP rate
    BCS field_due
    RTS
.field_due
    LDA in_field
    BEQ field_run
    INC overruns            \ the last frame is still drawing: this one waits for the next field
    RTS
.field_run
    LDA #0
    STA since_frame
    INC in_field
    JSR start_beam_timer
    LDA #&02                \ vertical sync's flag in the system VIA, cleared, so that interrupts can come in
    STA SYSTEM_VIA_IFR
    LDA MOS_A_COPY
    PHA
    LDX #ZP_FIRST           \ the zero page used here
.field_save
    LDA 0, X
    PHA
    INX
    CPX #ZP_LAST + 1
    BNE field_save
    PHP
    SEI
    LDA owed
    STA to_step
    LDA #0
    STA owed
    PLP
    CLI
    JSR bullets_frame
    JSR step_and_collect
    JSR sort
    JSR render_all
    JSR draw_list
    SEI
    LDA #&FF                \ how long it took
    SEC
    SBC USER_VIA_T2_HIGH
    STA field_time
    CMP field_longest
    BCC field_timed
    STA field_longest
.field_timed
    LDX #ZP_LAST
.field_restore
    PLA
    STA 0, X
    DEX
    CPX #ZP_FIRST - 1
    BNE field_restore
    PLA
    STA MOS_A_COPY
    DEC in_field
    RTS

\ step_and_collect: move each tank a step, and list those to redraw, with the lowest line each reaches.
.step_and_collect
    LDA #0
    STA count
    LDX #SPRITES - 1
.collect_loop
    LDA placed, X
    BNE collect_placed
    JMP collect_next
.collect_placed
    JSR step_object
    JMP collect_still

\ step_object: move object X the steps owed, towards its target; a tank's angles too.
.step_object
    LDA to_step
    STA top                 \ the steps to take: one, or more after missed fields
    LDA fly, X
    BEQ step_loop
.fly_loop                   \ flying: on by its step, until it leaves the area
    CLC
    LDA x16_lo, X
    ADC dx_lo, X
    STA x16_lo, X
    LDA x16_hi, X
    ADC dx_hi, X
    STA x16_hi, X
    CLC
    LDA y16_lo, X
    ADC dy_lo, X
    STA y16_lo, X
    LDA y16_hi, X
    ADC dy_hi, X
    STA y16_hi, X
    DEC top
    BNE fly_loop
    LDA x16_lo, X           \ x16 below the left? (Below 0, it is far beyond the right.)
    CMP area_left
    LDA x16_hi, X
    SBC area_left + 1
    BCC fly_out
    LDA area_right          \ beyond the right?
    CMP x16_lo, X
    LDA area_right + 1
    SBC x16_hi, X
    BCC fly_out
    LDA y16_lo, X
    CMP area_top
    LDA y16_hi, X
    SBC area_top + 1
    BCC fly_out
    LDA area_bottom
    CMP y16_lo, X
    LDA area_bottom + 1
    SBC y16_hi, X
    BCC fly_out
    RTS
.fly_out
    LDA #0
    STA shown, X
    STA fly, X
    RTS
.step_loop
    LDA steps, X
    BNE step_go
    RTS
.step_go
    CLC
    LDA x16_lo, X
    ADC dx_lo, X
    STA x16_lo, X
    LDA x16_hi, X
    ADC dx_hi, X
    STA x16_hi, X
    CLC
    LDA y16_lo, X
    ADC dy_lo, X
    STA y16_lo, X
    LDA y16_hi, X
    ADC dy_hi, X
    STA y16_hi, X
    CPX #SPRITES
    BCS step_moved
    CLC                     \ the angles, modulo a turn
    LDA a16_lo, X
    ADC da_lo, X
    STA a16_lo, X
    LDA a16_hi, X
    ADC da_hi, X
    AND #3
    STA a16_hi, X
    CLC
    LDA a16_lo + SPRITES, X
    ADC da_lo + SPRITES, X
    STA a16_lo + SPRITES, X
    LDA a16_hi + SPRITES, X
    ADC da_hi + SPRITES, X
    AND #3
    STA a16_hi + SPRITES, X
.step_moved
    DEC steps, X
    BNE step_next
    LDA tx_lo, X            \ there: exactly
    STA x16_lo, X
    LDA tx_hi, X
    STA x16_hi, X
    LDA ty_lo, X
    STA y16_lo, X
    LDA ty_hi, X
    STA y16_hi, X
    CPX #SPRITES
    BCS step_there
    JSR arrive_angles
.step_there
    LDA vanish, X
    BEQ step_done
    LDA #0
    STA shown, X
.step_done
    RTS
.step_next
    DEC top
    BEQ step_last
    JMP step_loop
.step_last
    RTS

.collect_still
    LDA shown, X
    BNE collect_shown
    LDA drawn, X
    BNE collect_hide
    JMP collect_next
.collect_hide
    LDA #&40
    STA next_flags, X
    LDA sprite_y, X
    STA next_y, X
    JMP collect_add
.collect_shown
    LDA y16_lo, X           \ y = y16 / 16
    LSR A
    LSR A
    LSR A
    LSR A
    STA tmp
    LDA y16_hi, X
    ASL A
    ASL A
    ASL A
    ASL A
    ORA tmp
    STA next_y, X
    LDA x16_lo, X           \ x = x16 / 16: its low 8 bits, and bit 8 as bit 7 of the flags
    LSR A
    LSR A
    LSR A
    LSR A
    STA tmp
    LDA x16_hi, X
    ASL A
    ASL A
    ASL A
    ASL A
    ORA tmp
    STA next_x, X
    LDA x16_hi, X
    AND #&10
    ASL A
    ASL A
    ASL A
    STA next_flags, X
    LDA next_x, X           \ the shift: x's pixel in its byte
    AND #3
    STA next_frame, X
    TXA                     \ the angles, rounded to the nearest of 64
    TAY
    JSR angle_now
    STA next_hull, X
    TXA
    CLC
    ADC #SPRITES
    TAY
    JSR angle_now
    STA next_turret, X
    LDA drawn, X            \ drawn just so already?
    BEQ collect_add
    LDA next_frame, X
    CMP sprite_frame, X
    BNE collect_add
    LDA next_hull, X
    CMP sprite_hull, X
    BNE collect_add
    LDA next_turret, X
    CMP sprite_turret, X
    BNE collect_add
    LDA next_y, X
    CMP sprite_y, X
    BNE collect_add
    LDA next_x, X           \ col8 = (x AND &1FC) * 2
    AND #&FC
    ASL A
    CMP sprite_col8_lo, X
    BNE collect_add
    LDA #0
    ROL A
    STA tmp
    LDA next_flags, X
    ASL A
    LDA #0
    ROL A
    ASL A
    ORA tmp
    CMP sprite_col8_hi, X
    BEQ collect_next
.collect_add
    LDA late, X             \ left over last field: first this time
    BEQ collect_on_time
    LDA #0
    BEQ collect_key
.collect_on_time
    LDA next_y, X           \ the key: the lower of where it goes and where it is drawn
    LDY drawn, X
    BEQ collect_key
    CMP sprite_y, X
    BCS collect_key
    LDA sprite_y, X
.collect_key
    LDY count
    STA list_key, Y
    TXA
    STA list_id, Y
    INC count
.collect_next
    DEX
    BMI collect_done
    JMP collect_loop
.collect_done
    RTS

\ angle_now: A = angle Y, in sixteenths, rounded to a 64th of a turn, 0 to 63. X kept.
.angle_now
    LDA a16_lo, Y
    CLC
    ADC #8
    PHP
    LSR A
    LSR A
    LSR A
    LSR A
    STA tmp
    PLP
    LDA a16_hi, Y
    ADC #0
    ASL A
    ASL A
    ASL A
    ASL A
    ORA tmp
    AND #63
    RTS

\ sort: the list, by key, lowest first (an insertion sort: the list is short).
.sort
    LDX #1
.sort_outer
    CPX count
    BCS sort_done
    LDA list_key, X
    STA sort_key
    LDA list_id, X
    STA sort_id
    TXA
    TAY
.sort_inner
    CPY #0
    BEQ sort_place
    LDA list_key - 1, Y
    CMP sort_key
    BCC sort_place
    BEQ sort_place
    STA list_key, Y
    LDA list_id - 1, Y
    STA list_id, Y
    DEY
    JMP sort_inner
.sort_place
    LDA sort_key
    STA list_key, Y
    LDA sort_id
    STA list_id, Y
    INX
    JMP sort_outer
.sort_done
    RTS

\ draw_list: redraw the listed sprites, each when the beam is out of its way: each time the first in the list that
\ can be drawn now, so that while the beam passes some, others are drawn. Drawn ones are marked with bit 7.
.draw_list
    LDA count
    STA flags               \ how many are left
.draw_list_scan
    LDA flags
    BNE draw_list_pass
    RTS
.draw_list_pass
    LDA #&FF                \ out of time? leave the rest for the next field, marked late
    SEC
    SBC USER_VIA_T2_HIGH
    CMP budget
    BCC draw_list_in_time
    JMP draw_list_out_of_time
.draw_list_in_time
    LDX #0
.draw_list_try
    CPX count
    BCS draw_list_scan_again \ none can go yet: look again
    LDA list_id, X
    BMI draw_list_skip
    STX entry_y
    TAX
    STX sprite
    LDA next_flags, X
    STA new_flags
    LDA next_x, X
    STA new_x
    LDA next_y, X
    STA new_y
    LDA next_frame, X
    STA new_frame
    JSR region
    JSR beam_clear
    BCC draw_list_later
    JSR lift
    LDX sprite
    JSR set_buffers
    LDA drawn, X
    BEQ draw_list_draw
    JSR restore
.draw_list_draw
    BIT new_flags
    BVS draw_list_relay
    JSR save_and_draw
.draw_list_relay
    JSR relay
.draw_list_drawn
    LDX sprite
    LDA #0
    STA late, X
    LDX entry_y
    LDA list_id, X
    ORA #&80
    STA list_id, X
    DEC flags
    JMP draw_list_scan
.draw_list_later
    LDX entry_y
.draw_list_skip
    INX
    JMP draw_list_try
.draw_list_scan_again
    JMP draw_list_scan
.draw_list_out_of_time
    LDY #0
.draw_list_late
    LDA list_id, Y
    BMI draw_list_late_next
    TAX
    LDA #1
    STA late, X
    INC deferred
.draw_list_late_next
    INY
    CPY count
    BNE draw_list_late
    RTS
\ bullets_frame: move the bullets, take them all off the screen, and put them back where they are now.
.bullets_frame
    LDX #OBJECTS - 1
    LDA bullets_drawn
    BNE bullets_erase
.bullets_step_only
    LDA placed, X
    BEQ bullets_step_only_next
    JSR step_object
.bullets_step_only_next
    DEX
    CPX #SPRITES
    BCS bullets_step_only
    BCC bullets_drawing
.bullets_erase
    LDA b_drawn - SPRITES, X
    BEQ bullets_erase_next
    JSR erase_bullet
.bullets_erase_next
    LDA placed, X
    BEQ bullets_erase_step
    JSR step_object
.bullets_erase_step
    DEX
    CPX #SPRITES
    BCS bullets_erase
.bullets_drawing
    LDX #SPRITES
.bullets_draw
    LDA shown, X
    BEQ bullets_draw_next
    LDA y16_lo, X           \ the line: y16 / 16
    LSR A
    LSR A
    LSR A
    LSR A
    STA tmp
    LDA y16_hi, X
    ASL A
    ASL A
    ASL A
    ASL A
    ORA tmp
    STA b_line - SPRITES, X
    LDA x16_lo, X           \ x16 / 16: the pixel in its byte, then the byte column
    LSR A
    LSR A
    LSR A
    LSR A
    STA tmp
    LDA x16_hi, X
    ASL A
    ASL A
    ASL A
    ASL A
    ORA tmp                 \ x's low 8 bits
    TAY
    AND #3
    STA b_pixel - SPRITES, X
    TYA
    LSR A
    LSR A
    STA tmp
    LDA x16_hi, X
    AND #&10                \ bit 8 of x: 64 columns
    ASL A
    ASL A
    ORA tmp
    STA b_column - SPRITES, X
    JSR draw_bullet
.bullets_draw_next
    INX
    CPX #OBJECTS
    BNE bullets_draw
    RTS
\ lift: take off the bullets in the lines and byte columns of sprite `sprite`'s redraw, old place and new, in
\ the reverse of the order they were drawn, marking them lifted.
.lift
    LDA bullets_drawn       \ none: nothing to do
    BNE lift_some
    RTS
.lift_some
    LDX sprite
    LDA new_flags           \ the new place, unless it is being hidden
    AND #&40
    BNE lift_old_only
    LDA new_y
    STA lift_top
    STA lift_bottom
    LDA new_x               \ the byte column: x / 4, with bit 8 of x
    LSR A
    LSR A
    BIT new_flags
    BPL lift_new_column
    ORA #&40
.lift_new_column
    STA lift_left
    STA lift_right
    LDA drawn, X
    BEQ lift_extend
    LDA sprite_y, X
    CMP lift_top
    BCS lift_old_lower
    STA lift_top
.lift_old_lower
    CMP lift_bottom
    BCC lift_old_column
    STA lift_bottom
.lift_old_column
    JSR old_column
    CMP lift_left
    BCS lift_old_right
    STA lift_left
.lift_old_right
    CMP lift_right
    BCC lift_extend
    STA lift_right
    JMP lift_extend
.lift_old_only
    LDA drawn, X
    BNE lift_old_place
    RTS                     \ neither: nothing to lift
.lift_old_place
    LDA sprite_y, X
    STA lift_top
    STA lift_bottom
    JSR old_column
    STA lift_left
    STA lift_right
.lift_extend
    LDA lift_bottom         \ the tank's 16 lines and 5 byte columns
    CLC
    ADC #TILE_ROWS - 1
    STA lift_bottom
    LDA lift_right
    CLC
    ADC #TILE_COLS - 1
    STA lift_right
    LDX #OBJECTS - 1
.lift_loop
    LDA b_drawn - SPRITES, X
    BEQ lift_next
    LDA b_line - SPRITES, X \ the bullet's lines, line and line + 1, meet top to bottom?
    CMP lift_bottom
    BEQ lift_lines
    BCS lift_next
.lift_lines
    CLC
    ADC #1
    CMP lift_top
    BCC lift_next
    LDA b_column - SPRITES, X   \ and its byte columns, column and column + 1, left to right?
    CMP lift_right
    BEQ lift_columns
    BCS lift_next
.lift_columns
    CLC
    ADC #1
    CMP lift_left
    BCC lift_next
    JSR erase_bullet
    LDA #1
    STA b_lifted - SPRITES, X
    INC bullets_lifted
.lift_next
    DEX
    CPX #SPRITES
    BCS lift_loop
    RTS

\ old_column: A = the byte column sprite X is drawn at, col8 / 8.
.old_column
    LDA sprite_col8_hi, X
    ASL A
    ASL A
    ASL A
    ASL A
    ASL A
    STA tmp
    LDA sprite_col8_lo, X
    LSR A
    LSR A
    LSR A
    ORA tmp
    RTS

\ relay: put back the lifted bullets, in order.
.relay
    LDA bullets_lifted
    BNE relay_some
    RTS
.relay_some
    LDA #0
    STA bullets_lifted
    LDX #SPRITES
.relay_loop
    LDA b_lifted - SPRITES, X
    BEQ relay_next
    LDA #0
    STA b_lifted - SPRITES, X
    JSR draw_bullet
.relay_next
    INX
    CPX #OBJECTS
    BNE relay_loop
    RTS

.default_area       EQUW 0, 0, BULLET_MAX_X * 16, BULLET_MAX_Y * 16
.bullet_mask0       EQUB &CC, &66, &33, &11     \ two pixels from pixel 0, 1, 2 or 3 of a byte
.bullet_mask1       EQUB &00, &00, &00, &88     \ and what spills into the next byte
.bullet_fill        EQUB &00, &0F, &F0, &FF     \ colours 0 to 3 in every pixel

\ region: the lines the redraw of tank X touches, old and new, as beam units in top and bottom, with a unit's margin
\ each side.
.region
    LDX sprite
    LDA new_y
    STA top
    STA bottom
    LDA drawn, X
    BEQ region_units
    LDA sprite_y, X
    CMP top
    BCS region_lower
    STA top
.region_lower
    CMP bottom
    BCC region_units
    STA bottom
.region_units
    LDA top
    LSR A
    LSR A
    BEQ region_top
    SEC
    SBC #1
.region_top
    STA top
    LDA bottom              \ (bottom + 16) / 4 + 1 = bottom / 4 + 5
    LSR A
    LSR A
    CLC
    ADC #5
    STA bottom
    RTS

.start_beam_timer
    LDA #&FF
    STA USER_VIA_T2_LOW
    STA USER_VIA_T2_HIGH    \ writing the high byte loads the count and starts it
    RTS

\ beam_unit: A = where the beam is, 0 to 77, in 4-line units from the top visible line.
.beam_unit
    LDA #&FF
    SEC
    SBC USER_VIA_T2_HIGH
    CLC
    ADC #BEAM_VSYNC_UNIT
.beam_unit_wrap
    CMP #BEAM_FIELD_UNITS
    BCC beam_unit_done
    SBC #BEAM_FIELD_UNITS
    JMP beam_unit_wrap
.beam_unit_done
    RTS

\ beam_clear: carry set if the beam is outside top to bottom, and won't reach top within BEAM_REDRAW_UNITS.
.beam_clear
    JSR beam_unit
    STA beam
    CMP top
    BCC beam_clear_outside
    LDA bottom
    CMP beam
    BCS beam_clear_no       \ inside
.beam_clear_outside
    LDA top
    SEC
    SBC beam
    BCS beam_clear_distance
    ADC #BEAM_FIELD_UNITS
.beam_clear_distance
    CMP #BEAM_REDRAW_UNITS + 1
    RTS
.beam_clear_no
    CLC
    RTS

\ wait_for_beam: until beam_clear.
.wait_for_beam
    JSR beam_clear
    BCC wait_for_beam
    RTS

\ render_all: render each listed tank whose tile is out of date.
.render_all
    LDY #0
.render_all_next
    CPY count
    BCS render_all_done
    LDA list_id, Y
    TAX
    JSR needs_render
    BEQ render_all_skip
    TYA
    PHA
    JSR render
    PLA
    TAY
.render_all_skip
    INY
    JMP render_all_next
.render_all_done
    RTS

\ needs_render: A not 0 (and Z clear) if tank X is to be shown and its tile doesn't hold its next picture. X kept.
.needs_render
    LDA next_flags, X
    AND #&40
    BNE needs_render_no     \ being hidden
    LDA tile_valid, X
    BEQ needs_render_yes
    LDA next_frame, X
    CMP tile_shift, X
    BNE needs_render_yes
    LDA next_hull, X
    CMP tile_hull, X
    BNE needs_render_yes
    LDA next_turret, X
    CMP tile_turret, X
    BNE needs_render_yes
.needs_render_no
    LDA #0
    RTS
.needs_render_yes
    LDA #1
    RTS

\ render: tank X's picture into its tile, for its next shift, hull angle and turret angle. X kept.
.render
    STX render_sprite
    LDA next_frame, X
    STA tile_shift, X
    STA r_shift
    LDA next_hull, X
    STA tile_hull, X
    LDA next_turret, X
    STA tile_turret, X
    LDA #1
    STA tile_valid, X
    LDA sprite_design, X
    STA r_design
    TXA                     \ the tile's page, into the spreading's stores
    CLC
    ADC #HI(TILES)
    STA emm0 + 2
    STA ess0 + 2
    STA emm1 + 2
    STA ess1 + 2
    STA emm2 + 2
    STA ess2 + 2
    STA emm3 + 2
    STA ess3 + 2
    STA emm4 + 2
    STA ess4 + 2
    LDA r_shift             \ the shift's pages of the tables
    CLC
    ADC #HI(TAB_A)
    STA em_a0 + 2
    STA em_a1 + 2
    STA es_a0 + 2
    STA es_a1 + 2
    ADC #HI(TAB_B) - HI(TAB_A)
    STA em_b0 + 2
    STA em_b1 + 2
    STA es_b0 + 2
    STA es_b1 + 2
    ADC #HI(TAB_C) - HI(TAB_B)
    STA em_c0 + 2
    STA em_c1 + 2
    STA es_c0 + 2
    STA es_c1 + 2
    LDX render_sprite       \ BUF cleared in the turret's rows: the hull's are written whole
    LDA tile_turret, X
    LDX #STORED
    JSR find_picture
    JSR rows
    STA render_clear_step
    LDA #0
    LDY r_rows
.render_clear
    STA BUF_M0, X
    STA BUF_M1, X
    STA BUF_I0, X
    STA BUF_I1, X
.render_clear_step
    INX                     \ PATCHED: INX or DEX
    DEY
    BNE render_clear
    LDA #TILE_ROWS          \ the rows in use: the hull's and the turret's
    STA r_top
    LDA #0
    STA r_bottom
    LDX render_sprite
    LDA tile_hull, X
    LDX #0
    JSR find_picture
    JSR hull
    LDX render_sprite
    LDA tile_turret, X
    LDX #STORED
    JSR find_picture
    JSR turret
    LDX render_sprite
    LDA r_top
    STA tile_top, X
    LDA r_bottom
    STA tile_bottom, X
    TAX                     \ spread rows r_top to r_bottom into the tile
    INX
    STX r_end
    LDY r_top
.spread
    LDX BUF_M0, Y
.em_a0
    LDA TAB_A, X            \ PATCHED: the shift's page
.emm0
    STA TILES + 0 + 0, Y     \ PATCHED: the tile's page
.em_b0
    LDA TAB_B, X
.emm1
    STA TILES + 0 + 16, Y
.em_c0
    LDA TAB_C, X
    STA r_spill
    LDX BUF_M1, Y
.em_a1
    LDA TAB_A, X
    ORA r_spill
.emm2
    STA TILES + 0 + 32, Y
.em_b1
    LDA TAB_B, X
.emm3
    STA TILES + 0 + 48, Y
.em_c1
    LDA TAB_C, X
.emm4
    STA TILES + 0 + 64, Y
    LDX BUF_I0, Y
.es_a0
    LDA TAB_A, X            \ PATCHED: the shift's page
.ess0
    STA TILES + 80 + 0, Y     \ PATCHED: the tile's page
.es_b0
    LDA TAB_B, X
.ess1
    STA TILES + 80 + 16, Y
.es_c0
    LDA TAB_C, X
    STA r_spill
    LDX BUF_I1, Y
.es_a1
    LDA TAB_A, X
    ORA r_spill
.ess2
    STA TILES + 80 + 32, Y
.es_b1
    LDA TAB_B, X
.ess3
    STA TILES + 80 + 48, Y
.es_c1
    LDA TAB_C, X
.ess4
    STA TILES + 80 + 64, Y
    INY
    CPY r_end
    BEQ render_done
    JMP spread
.render_done
    LDX render_sprite
    RTS

\ find_picture: r_ptr to the picture for angle A, 0 to 63, of the design's hull (X = 0) or turret (X = 17); r_hflip 1 if
\ it is to be flipped left for right, r_vflip 1 if top for bottom.
\ a in 0-16: picture a. 17-32: 32 - a, flipped left for right. 33-48: a - 32, flipped both ways. 49-63: 64 - a,
\ flipped top for bottom.
.find_picture
    STX r_base
    AND #63
    LDX #0
    STX r_vflip
    CMP #17
    BCC picture_angle
    CMP #33
    BCS picture_lower
    EOR #&FF                \ 32 - a
    SEC
    ADC #32
    LDX #1
    BNE picture_angle
.picture_lower
    CMP #49
    BCS picture_last
    SEC
    SBC #32
    LDX #1
    STX r_vflip
    BNE picture_angle
.picture_last
    EOR #&FF                \ 64 - a
    SEC
    ADC #64
    LDY #1
    STY r_vflip
.picture_angle
    CLC
    ADC r_base
    LDY r_design
    BEQ picture_design
    ADC #2 * STORED
.picture_design
    ASL A
    TAY
    LDA POINTERS, Y
    STA r_ptr
    LDA POINTERS + 1, Y
    STA r_ptr + 1
    STX r_hflip
    RTS

\ rows: from the picture's +0, its first row, and +1, how many: X the first row painted, r_top and r_bottom taken
\ out to its rows, and A the step to the next row, INX, or DEX when flipped top for bottom
INX_OPCODE = &E8
DEX_OPCODE = &CA
.rows
    LDY #1
    LDA (r_ptr), Y
    STA r_rows
    DEY
    LDA (r_ptr), Y
    LDX r_vflip
    BNE rows_up
    TAX                     \ rows first to first + n - 1
    CPX r_top
    BCS rows_top_kept
    STX r_top
.rows_top_kept
    CLC
    ADC r_rows
    SEC
    SBC #1
    CMP r_bottom
    BCC rows_bottom_kept
    STA r_bottom
.rows_bottom_kept
    LDA #INX_OPCODE
    RTS
.rows_up
    EOR #15                 \ rows 15 - first up to 16 - first - n
    TAX
    CPX r_bottom
    BCC rows_bottom_up
    STX r_bottom
.rows_bottom_up
    SEC
    SBC r_rows
    CLC
    ADC #1
    CMP r_top
    BCS rows_top_up
    STA r_top
.rows_top_up
    LDA #DEX_OPCODE
    RTS

\ hull: its rows into BUF, 2 bytes each from +2, all ink
.hull
    JSR rows
    STA hull_plain_step
    STA hull_flipped_step
    LDA r_rows
    ASL A
    ADC #2
    STA r_end
    LDY #2
    LDA r_hflip
    BNE hull_flipped
.hull_plain
    LDA (r_ptr), Y
    STA BUF_M0, X
    STA BUF_I0, X
    INY
    LDA (r_ptr), Y
    STA BUF_M1, X
    STA BUF_I1, X
    INY
.hull_plain_step
    INX                     \ PATCHED: INX or DEX
    CPY r_end
    BNE hull_plain
    RTS
.hull_flipped
    LDA (r_ptr), Y
    STA hf0 + 1
.hf0
    LDA REV
    STA BUF_M1, X
    STA BUF_I1, X
    INY
    LDA (r_ptr), Y
    STA hf1 + 1
.hf1
    LDA REV
    STA BUF_M0, X
    STA BUF_I0, X
    INY
.hull_flipped_step
    INX                     \ PATCHED: INX or DEX
    CPY r_end
    BNE hull_flipped
    RTS

\ turret: its rows over BUF, from +2: mask and contrast 2 bytes each. A pixel it covers is ink unless it is
\ contrast: BUF's ink = (ink OR mask) EOR contrast.
.turret
    JSR rows
    STA turret_plain_step
    STA turret_flipped_step
    LDA r_rows
    ASL A
    ASL A
    ADC #2
    STA r_end
    LDY #2
    LDA r_hflip
    BNE turret_flipped
.turret_plain
    LDA (r_ptr), Y
    STA r_t0
    ORA BUF_M0, X
    STA BUF_M0, X
    INY
    LDA (r_ptr), Y
    STA r_t1
    ORA BUF_M1, X
    STA BUF_M1, X
    INY
    LDA BUF_I0, X
    ORA r_t0
    EOR (r_ptr), Y
    STA BUF_I0, X
    INY
    LDA BUF_I1, X
    ORA r_t1
    EOR (r_ptr), Y
    STA BUF_I1, X
    INY
.turret_plain_step
    INX                     \ PATCHED: INX or DEX
    CPY r_end
    BNE turret_plain
    RTS
.turret_flipped
    LDA (r_ptr), Y
    STA tf0 + 1
.tf0
    LDA REV
    STA r_t1
    ORA BUF_M1, X
    STA BUF_M1, X
    INY
    LDA (r_ptr), Y
    STA tf1 + 1
.tf1
    LDA REV
    STA r_t0
    ORA BUF_M0, X
    STA BUF_M0, X
    INY
    LDA (r_ptr), Y
    STA tf2 + 1
    LDA BUF_I1, X
    ORA r_t1
.tf2
    EOR REV
    STA BUF_I1, X
    INY
    LDA (r_ptr), Y
    STA tf3 + 1
    LDA BUF_I0, X
    ORA r_t0
.tf3
    EOR REV
    STA BUF_I0, X
    INY
.turret_flipped_step
    INX                     \ PATCHED: INX or DEX
    CPY r_end
    BNE turret_flipped
    RTS


.code_end
ASSERT code_end <= TILES

\ Each tank's state
.drawn              SKIP SPRITES
.sprite_y           SKIP SPRITES    \ as drawn: the window's top line
.sprite_frame       SKIP SPRITES    \ its shift
.sprite_hull        SKIP SPRITES
.sprite_turret      SKIP SPRITES
.sprite_top         SKIP SPRITES    \ the tile rows drawn
.sprite_bottom      SKIP SPRITES
.sprite_col8_lo     SKIP SPRITES
.sprite_col8_hi     SKIP SPRITES
.sprite_contrast    SKIP SPRITES
.sprite_xor         SKIP SPRITES
.sprite_design      SKIP SPRITES
.tile_valid         SKIP SPRITES    \ what its tile holds
.tile_shift         SKIP SPRITES
.tile_hull          SKIP SPRITES
.tile_turret        SKIP SPRITES
.tile_top           SKIP SPRITES
.tile_bottom        SKIP SPRITES
.save_lo            FOR t, 0, SPRITES - 1: EQUB LO(SAVES + (t DIV 3) * 256 + (t MOD 3) * 80): NEXT
.save_hi            FOR t, 0, SPRITES - 1: EQUB HI(SAVES + (t DIV 3) * 256 + (t MOD 3) * 80): NEXT
\ Turning on its own: a tank's hull at 0 to 5, its turret at 6 to 11
.a16_lo             SKIP 2 * SPRITES    \ the angle, in sixteenths of a 64th of a turn, 0 to 1023
.a16_hi             SKIP 2 * SPRITES
.da_lo              SKIP 2 * SPRITES    \ its step each field
.da_hi              SKIP 2 * SPRITES
.ta                 SKIP 2 * SPRITES    \ its target, 0 to 63
.next_hull          SKIP SPRITES        \ what field will draw
.next_turret        SKIP SPRITES
.hull_step          SKIP 2
.turret_step        SKIP 2
.render_sprite      SKIP 1
\ Moving on its own
.placed             SKIP OBJECTS    \ given a target yet
.shown              SKIP OBJECTS
.picture            SKIP OBJECTS
.steps              SKIP OBJECTS    \ fields left to the target
.x16_lo             SKIP OBJECTS    \ where it is, in sixteenths of a pixel
.x16_hi             SKIP OBJECTS
.y16_lo             SKIP OBJECTS
.y16_hi             SKIP OBJECTS
.dx_lo              SKIP OBJECTS    \ its step each field
.dx_hi              SKIP OBJECTS
.dy_lo              SKIP OBJECTS
.dy_hi              SKIP OBJECTS
.tx_lo              SKIP OBJECTS    \ its target
.tx_hi              SKIP OBJECTS
.ty_lo              SKIP OBJECTS
.ty_hi              SKIP OBJECTS
.in_field           SKIP 1
.rate               SKIP 1          \ fields a frame
.budget             SKIP 1          \ units into a frame after which no redraw starts
.since_frame        SKIP 1          \ fields since the last frame
.owed               SKIP 1          \ fields since field last stepped
.to_step            SKIP 1
.busy               SKIP 1
.ticks_seen         SKIP 1
.last_tick          SKIP 2
.hud_on             SKIP 1          \ the clock runs: clock has been called
.hud_minutes        SKIP 1          \ the clock, in decimal
.hud_seconds        SKIP 1
.hud_sub            SKIP 1          \ fields to the next second
.hud_wanted         SKIP 6          \ the clock's characters, MMmSSs
.hud_digits         SKIP 6          \ and as drawn, or 0 if none
.hud_health         SKIP SPRITES    \ each tank's health as drawn, or &FF if none
.hud_count          SKIP 1          \ scores: the number of tanks
.status_start                       \ in the order status sends them
.fields             SKIP 2
.skipped            SKIP 1
.overruns           SKIP 1
.prediction         SKIP 2
.last_interval      SKIP 1
.field_time         SKIP 1          \ how long the last field's work took, in 256-microsecond units
.field_longest      SKIP 1          \ and the longest
.deferred           SKIP 1          \ redraws left to the next field, for want of time
.status_end
\ The pixels of a health bar 48 pixels long for health 0 to 100, and those of a byte for 0 to 4 pixels from the left
.bar_pixels
FOR h, 0, 100
    EQUB (h * 48 + 99) DIV 100
NEXT
.bar_byte           EQUB &00, &88, &CC, &EE, &FF
.data_end
ASSERT data_end <= TILES

\ Each tank's tile, a page each: its mask plane, then its select plane, then the mask it was last drawn with, each as
\ 5 byte columns of 16 rows
ORG &9200
.TILES              SKIP SPRITES * 256
.SAVES              SKIP 2 * 256        \ the screen under each tank, by column then row, three to a page
.BUF_M0             SKIP TILE_ROWS      \ BUF: a picture at a bit a pixel, 2 bytes a row, as 4 columns of rows
.BUF_M1             SKIP TILE_ROWS
.BUF_I0             SKIP TILE_ROWS
.BUF_I1             SKIP TILE_ROWS
.tiles_end
ASSERT tiles_end <= &9B00

\ The bullets' state, and more, under the line tables
ORG &9B00
.bullets_data
.b_drawn            SKIP BULLETS    \ each bullet as drawn: drawn at all
.b_lifted           SKIP BULLETS    \ lifted off for a sprite's redraw
.b_line             SKIP BULLETS
.b_column           SKIP BULLETS    \ its byte column, x / 4
.b_pixel            SKIP BULLETS    \ its first pixel in that byte, x AND 3
.b_wide             SKIP BULLETS    \ over two bytes
.b_addr0_lo         SKIP BULLETS    \ the screen addresses of its lines
.b_addr0_hi         SKIP BULLETS
.b_addr1_lo         SKIP BULLETS
.b_addr1_hi         SKIP BULLETS
.bullets_drawn      SKIP 1
.bullets_lifted     SKIP 1
.b_save0            SKIP BULLETS    \ what was under it: line 1, bytes 1 and 2; line 2, bytes 1 and 2
.b_save1            SKIP BULLETS
.b_save2            SKIP BULLETS
.b_save3            SKIP BULLETS
.vanish             SKIP OBJECTS    \ to be hidden on getting there
.fly                SKIP OBJECTS    \ moving on by its step, without a target
.area_left          SKIP 2          \ where bullets may fly, in sixteenths of a pixel: left, top, right, bottom
.area_top           SKIP 2
.area_right         SKIP 2
.area_bottom        SKIP 2
.next_flags         SKIP SPRITES    \ what field will draw
.next_x             SKIP SPRITES
.next_y             SKIP SPRITES
.next_frame         SKIP SPRITES    \ the shift
.list_id            SKIP SPRITES
.list_key           SKIP SPRITES
.late               SKIP SPRITES    \ left over by the last field
.bullets_end
ASSERT bullets_end <= line_lo

\ Below here, the code that reads and writes the screen: at &A000-&AFFF, the only part of the private RAM whose code
\ reaches the shadow screen.
ORG &A000

.checksum
    LDY #6
    LDA (block), Y
    STA count               \ the page to stop at
    DEY
    LDA (block), Y
    STA p + 1
    LDA #0
    STA sum
    STA sum + 1
    STA p
    TAY
.checksum_loop
    LDA (p), Y
    CLC
    ADC sum
    STA sum
    BCC checksum_next
    INC sum + 1
.checksum_next
    INY
    BNE checksum_loop
    INC p + 1
    LDA p + 1
    CMP count
    BNE checksum_loop
    LDY #5
    LDA sum
    STA (block), Y
    INY
    LDA sum + 1
    STA (block), Y
    RTS

\ restore: put back the screen under tank X, under the mask it was drawn with: the tile rows it drew, each 5 byte
\ columns, written out, each with its own copies of the addresses that set_buffers patches (which the caller calls).
\ Bytes where nothing was drawn are left alone.
.restore
    LDA #0
    STA drawn, X
    LDA sprite_col8_lo, X
    STA col8
    LDA sprite_col8_hi, X
    STA col8 + 1
    LDA sprite_bottom, X
    STA last
    LDA sprite_y, X
    CLC
    ADC sprite_top, X
    STA line
    LDA sprite_top, X
    PHA
    JSR line_pointer
    PLA
    TAX
.restore_row
.rk0
    LDA TILES + 160, X   \ PATCHED: the tile's page; the mask kept
    BEQ rnext0            \ nothing was drawn here
    STA tmp
    LDY #0
.rs0
    LDA &FFFF, X            \ PATCHED: the save buffer
    EOR (p), Y
    AND tmp
    EOR (p), Y
    STA (p), Y
.rnext0
.rk1
    LDA TILES + 176, X   \ PATCHED: the tile's page; the mask kept
    BEQ rnext1            \ nothing was drawn here
    STA tmp
    LDY #8
.rs1
    LDA &FFFF, X            \ PATCHED: the save buffer
    EOR (p), Y
    AND tmp
    EOR (p), Y
    STA (p), Y
.rnext1
.rk2
    LDA TILES + 192, X   \ PATCHED: the tile's page; the mask kept
    BEQ rnext2            \ nothing was drawn here
    STA tmp
    LDY #16
.rs2
    LDA &FFFF, X            \ PATCHED: the save buffer
    EOR (p), Y
    AND tmp
    EOR (p), Y
    STA (p), Y
.rnext2
.rk3
    LDA TILES + 208, X   \ PATCHED: the tile's page; the mask kept
    BEQ rnext3            \ nothing was drawn here
    STA tmp
    LDY #24
.rs3
    LDA &FFFF, X            \ PATCHED: the save buffer
    EOR (p), Y
    AND tmp
    EOR (p), Y
    STA (p), Y
.rnext3
.rk4
    LDA TILES + 224, X   \ PATCHED: the tile's page; the mask kept
    BEQ rnext4            \ nothing was drawn here
    STA tmp
    LDY #32
.rs4
    LDA &FFFF, X            \ PATCHED: the save buffer
    EOR (p), Y
    AND tmp
    EOR (p), Y
    STA (p), Y
.rnext4
    CPX last
    BEQ restore_done
    INX
    LDA line                \ the next line: within the character row, or from the table
    AND #7
    BEQ restore_table
    INC p
    INC line
    JMP restore_row
.restore_table
    JSR line_pointer
    JMP restore_row
.restore_done
    RTS

\ save_and_draw: draw tank `sprite` from its tile at the entry's place, saving the screen under it first, and keeping
\ the mask it is drawn with; after set_buffers. Bytes where the tank has nothing are left alone.
.save_and_draw
    LDX sprite
    LDA #1
    STA drawn, X
    LDA new_y
    STA sprite_y, X
    LDA next_frame, X
    STA sprite_frame, X
    LDA next_hull, X
    STA sprite_hull, X
    LDA next_turret, X
    STA sprite_turret, X
    LDA tile_bottom, X
    STA sprite_bottom, X
    STA last
    LDA tile_top, X
    STA sprite_top, X
    LDA sprite_contrast, X
    STA contrast
    LDA sprite_xor, X
    STA xor
    LDA new_flags           \ col8 = (x AND &1FC) * 2, with bit 8 of x from bit 7 of the flags
    ASL A
    LDA #0
    ROL A
    STA col8 + 1
    LDA new_x
    AND #&FC
    ASL A
    STA col8
    ROL col8 + 1
    STA sprite_col8_lo, X
    LDA col8 + 1
    STA sprite_col8_hi, X
    LDA new_y
    CLC
    ADC sprite_top, X
    STA line
    LDA sprite_top, X
    PHA
    JSR line_pointer
    PLA
    TAX
.draw_row
.dm0
    LDA TILES + 0, X     \ PATCHED: the tile's page; its mask
.dk0
    STA TILES + 160, X   \ kept for the restore
    BEQ dnext0            \ nothing here
    LDY #0
    LDA (p), Y
.ds0
    STA &FFFF, X            \ PATCHED: the save buffer
.dsel0
    LDA TILES + 80, X
    AND xor
    EOR contrast
    EOR (p), Y
.dmm0
    AND TILES + 0, X
    EOR (p), Y
    STA (p), Y
.dnext0
.dm1
    LDA TILES + 16, X     \ PATCHED: the tile's page; its mask
.dk1
    STA TILES + 176, X   \ kept for the restore
    BEQ dnext1            \ nothing here
    LDY #8
    LDA (p), Y
.ds1
    STA &FFFF, X            \ PATCHED: the save buffer
.dsel1
    LDA TILES + 96, X
    AND xor
    EOR contrast
    EOR (p), Y
.dmm1
    AND TILES + 16, X
    EOR (p), Y
    STA (p), Y
.dnext1
.dm2
    LDA TILES + 32, X     \ PATCHED: the tile's page; its mask
.dk2
    STA TILES + 192, X   \ kept for the restore
    BEQ dnext2            \ nothing here
    LDY #16
    LDA (p), Y
.ds2
    STA &FFFF, X            \ PATCHED: the save buffer
.dsel2
    LDA TILES + 112, X
    AND xor
    EOR contrast
    EOR (p), Y
.dmm2
    AND TILES + 32, X
    EOR (p), Y
    STA (p), Y
.dnext2
.dm3
    LDA TILES + 48, X     \ PATCHED: the tile's page; its mask
.dk3
    STA TILES + 208, X   \ kept for the restore
    BEQ dnext3            \ nothing here
    LDY #24
    LDA (p), Y
.ds3
    STA &FFFF, X            \ PATCHED: the save buffer
.dsel3
    LDA TILES + 128, X
    AND xor
    EOR contrast
    EOR (p), Y
.dmm3
    AND TILES + 48, X
    EOR (p), Y
    STA (p), Y
.dnext3
.dm4
    LDA TILES + 64, X     \ PATCHED: the tile's page; its mask
.dk4
    STA TILES + 224, X   \ kept for the restore
    BEQ dnext4            \ nothing here
    LDY #32
    LDA (p), Y
.ds4
    STA &FFFF, X            \ PATCHED: the save buffer
.dsel4
    LDA TILES + 144, X
    AND xor
    EOR contrast
    EOR (p), Y
.dmm4
    AND TILES + 64, X
    EOR (p), Y
    STA (p), Y
.dnext4
    CPX last
    BEQ draw_done
    INX
    LDA line                \ the next line: within the character row, or from the table
    AND #7
    BEQ draw_table
    INC p
    INC line
    JMP draw_row
.draw_table
    JSR line_pointer
    JMP draw_row
.draw_done
    RTS

\ set_buffers: tank X's tile page and save buffer into restore's and draw's operands. X kept. A tank's save buffer
\ is one of three to a page, 80 bytes apart, so that no column's address carries into the next page.
.set_buffers
    TXA
    CLC
    ADC #HI(TILES)
    STA dm0 + 2
    STA dm1 + 2
    STA dm2 + 2
    STA dm3 + 2
    STA dm4 + 2
    STA dk0 + 2
    STA dk1 + 2
    STA dk2 + 2
    STA dk3 + 2
    STA dk4 + 2
    STA dsel0 + 2
    STA dsel1 + 2
    STA dsel2 + 2
    STA dsel3 + 2
    STA dsel4 + 2
    STA dmm0 + 2
    STA dmm1 + 2
    STA dmm2 + 2
    STA dmm3 + 2
    STA dmm4 + 2
    STA rk0 + 2
    STA rk1 + 2
    STA rk2 + 2
    STA rk3 + 2
    STA rk4 + 2
    LDA save_lo, X
    CLC
    STA ds0 + 1
    STA rs0 + 1
    ADC #16
    STA ds1 + 1
    STA rs1 + 1
    ADC #16
    STA ds2 + 1
    STA rs2 + 1
    ADC #16
    STA ds3 + 1
    STA rs3 + 1
    ADC #16
    STA ds4 + 1
    STA rs4 + 1
    LDA save_hi, X
    STA ds0 + 2
    STA rs0 + 2
    STA ds1 + 2
    STA rs1 + 2
    STA ds2 + 2
    STA rs2 + 2
    STA ds3 + 2
    STA rs3 + 2
    STA ds4 + 2
    STA rs4 + 2
    RTS

\ line_pointer: p = the screen address of line `line`, at the sprite's first byte column; then the next line.
.line_pointer
    LDY line
    LDA line_lo, Y
    CLC
    ADC col8
    STA p
    LDA line_hi, Y
    ADC col8 + 1
    STA p + 1
    INC line
    RTS


\ next_line: p to the next line down, from `line`: the next byte within a character row, else from the table.
.next_line
    LDA line
    AND #7
    BEQ next_line_table
    INC p                   \ a character row's 8 lines are in one aligned group of 8 bytes
    INC line
    RTS
.next_line_table
    JMP line_pointer

\ draw_bullet: draw bullet X at its place (b_line, b_column, b_pixel), saving what is under it, and keeping the
\ addresses of its two lines.
.draw_bullet
    LDY b_pixel - SPRITES, X
    LDA bullet_mask0, Y
    STA mask0
    LDA bullet_mask1, Y
    STA mask1
    STA b_wide - SPRITES, X
    LDY picture, X
    LDA bullet_fill, Y
    STA fill
    LDA #0                      \ col8 = column * 8, columns 0 to 79
    STA col8 + 1
    LDA b_column - SPRITES, X
    ASL A
    ASL A
    ROL col8 + 1                \ columns from 64 carry here
    ASL A
    ROL col8 + 1
    STA col8
    LDY b_line - SPRITES, X
    LDA line_lo, Y
    CLC
    ADC col8
    STA p
    STA b_addr0_lo - SPRITES, X
    LDA line_hi, Y
    ADC col8 + 1
    STA p + 1
    STA b_addr0_hi - SPRITES, X
    LDA line_lo + 1, Y
    CLC
    ADC col8
    STA b_addr1_lo - SPRITES, X
    LDA line_hi + 1, Y
    ADC col8 + 1
    STA b_addr1_hi - SPRITES, X
    LDY #0
    LDA (p), Y
    STA b_save0 - SPRITES, X
    EOR fill
    AND mask0
    EOR b_save0 - SPRITES, X
    STA (p), Y
    LDA mask1
    BEQ draw_bullet_line
    LDY #8
    LDA (p), Y
    STA b_save1 - SPRITES, X
    EOR fill
    AND mask1
    EOR b_save1 - SPRITES, X
    STA (p), Y
.draw_bullet_line
    LDA b_addr1_lo - SPRITES, X
    STA p
    LDA b_addr1_hi - SPRITES, X
    STA p + 1
    LDY #0
    LDA (p), Y
    STA b_save2 - SPRITES, X
    EOR fill
    AND mask0
    EOR b_save2 - SPRITES, X
    STA (p), Y
    LDA mask1
    BEQ draw_bullet_done
    LDY #8
    LDA (p), Y
    STA b_save3 - SPRITES, X
    EOR fill
    AND mask1
    EOR b_save3 - SPRITES, X
    STA (p), Y
.draw_bullet_done
    LDA b_drawn - SPRITES, X
    BNE draw_bullet_counted
    INC bullets_drawn
.draw_bullet_counted
    LDA #1
    STA b_drawn - SPRITES, X
    RTS

\ erase_bullet: put back what was under bullet X.
.erase_bullet
    LDA b_addr0_lo - SPRITES, X
    STA p
    LDA b_addr0_hi - SPRITES, X
    STA p + 1
    LDY #0
    LDA b_save0 - SPRITES, X
    STA (p), Y
    LDA b_wide - SPRITES, X
    BEQ erase_bullet_line
    LDY #8
    LDA b_save1 - SPRITES, X
    STA (p), Y
.erase_bullet_line
    LDA b_addr1_lo - SPRITES, X
    STA p
    LDA b_addr1_hi - SPRITES, X
    STA p + 1
    LDY #0
    LDA b_save2 - SPRITES, X
    STA (p), Y
    LDA b_wide - SPRITES, X
    BEQ erase_bullet_done
    LDY #8
    LDA b_save3 - SPRITES, X
    STA (p), Y
.erase_bullet_done
    LDA #0
    STA b_drawn - SPRITES, X
    DEC bullets_drawn
    RTS

\ The scores, at the right of the screen: a health bar for each tank in text row 5 + 4 * tank, columns 34 to 39, in
\ its ink, with an x in column 39 of the row above, after its name, once it is out; and the time left, in row 30,
\ columns 33 to 38, as MMmSSs, counted down by the field and drawn at each tick (the clock goes on counting while
\ ticks are late, and is drawn right when the next comes). The 32016 draws the rest, the names and the title, once.
\ Only what changed is drawn.
\
\ These run in calls, with the zero page from &78 to &80 and &83 and &84: measure_tick, for the clock, runs in the
\ middle of targets, which keeps count and flags, &81 and &82, and sets the rest afresh after.
hud_p = &78                 \ two bytes: the screen address
hud_glyph = &7A             \ two bytes: the character's 8 rows, in the MOS's font
hud_colour = &7C            \ the ink, in every pixel of a byte
hud_col = &7D               \ the text column
hud_i = &7E                 \ the tank, or the digit
hud_n = &7F                 \ a bar's pixels, or whether a digit has been shown
hud_line = &80              \ the screen line of the text row
hud_tmp = &83
hud_x = &84

\ scores: +5 the number of tanks, then each one's health, 0 to 100, 0 for out.
.scores
    LDY #5
    LDA (block), Y
    STA hud_tmp
    LDX #0
.scores_next
    CPX hud_tmp
    BCS scores_done
    CPX #SPRITES
    BCS scores_done
    TXA
    CLC
    ADC #6
    TAY
    LDA (block), Y
    CMP hud_health, X
    BEQ scores_same
    STA hud_health, X
    STX hud_i
    LDY hud_tmp             \ hud_bar uses hud_tmp
    STY hud_count
    JSR hud_bar
    LDA hud_count
    STA hud_tmp
    LDX hud_i
.scores_same
    INX
    JMP scores_next
.scores_done
    RTS

\ clock: +5 the minutes, +6 the seconds, each in decimal, 0 to &99 and &59: the clock, which the field counts down to
\ 0m00s, a second each 50 fields, and draws now. Minutes &FF: the clock stopped, as it is. A clock set is a new round,
\ on a panel drawn afresh: the scores and the clock as drawn are forgotten, so that all of them are drawn again.
.clock
    LDY #5
    LDA (block), Y
    CMP #&FF
    BEQ clock_stop
    LDX #SPRITES - 1
    LDA #&FF
.clock_forget_health
    STA hud_health, X
    DEX
    BPL clock_forget_health
    LDX #5
    LDA #0
.clock_forget_digits
    STA hud_digits, X
    DEX
    BPL clock_forget_digits
    LDY #5
    LDA (block), Y
    PHP
    SEI
    STA hud_minutes
    INY
    LDA (block), Y
    STA hud_seconds
    LDA #50
    STA hud_sub
    LDA #1
    STA hud_on
    PLP
    JMP hud_clock
.clock_stop
    LDA #0
    STA hud_on
    RTS

\ clock_field: the clock down by a field. In field, with interrupts off.
.clock_field
    DEC hud_sub
    BNE clock_field_done
    LDA #50
    STA hud_sub
    LDA hud_seconds
    ORA hud_minutes
    BEQ clock_field_done    \ 0m00s
    SED
    SEC
    LDA hud_seconds
    SBC #1
    BCS clock_field_seconds
    LDA hud_minutes         \ 0 seconds: a minute less, and 59
    SBC #0                  \ (the carry clear: 1 less)
    STA hud_minutes
    LDA #&59
.clock_field_seconds
    STA hud_seconds
    CLD
.clock_field_done
    RTS

\ hud_clock: the clock's characters that changed, as MMmSSs, the first blank if 0.
.hud_clock
    LDA #&FF
    STA hud_colour
    PHP
    SEI
    LDA hud_minutes
    STA hud_n
    LDA hud_seconds
    STA hud_x
    PLP
    LDA hud_n
    LSR A
    LSR A
    LSR A
    LSR A
    BEQ hud_clock_blank
    ORA #48
    BNE hud_clock_tens
.hud_clock_blank
    LDA #32
.hud_clock_tens
    STA hud_wanted
    LDA hud_n
    AND #&0F
    ORA #48
    STA hud_wanted + 1
    LDA #109                \ m
    STA hud_wanted + 2
    LDA hud_x
    LSR A
    LSR A
    LSR A
    LSR A
    ORA #48
    STA hud_wanted + 3
    LDA hud_x
    AND #&0F
    ORA #48
    STA hud_wanted + 4
    LDA #115                \ s
    STA hud_wanted + 5
    LDX #0
.hud_clock_digit
    LDA hud_wanted, X
    CMP hud_digits, X
    BEQ hud_clock_next
    STA hud_digits, X
    PHA
    TXA
    CLC
    ADC #33
    STA hud_col
    PLA
    STX hud_i
    LDY #30
    JSR hud_char
    LDX hud_i
.hud_clock_next
    INX
    CPX #6
    BNE hud_clock_digit
    RTS

\ text: +5 the text column, 32 to 39 (the panel), +6 the row, 0 to 31, +7 the colour, 0 to 3, +8 how many characters,
\ +9 on: those characters, 32 to 126, drawn on black from the MOS's font, as the scores are; any past column 39 left
\ out. With interrupts on, as targets draws the clock: a character takes about 1200 cycles, and the field keeps the
\ zero page it shares.
.text
    PHP
    CLI
    JSR text_all
    PLP
    RTS
.text_all
    LDY #7
    LDA (block), Y
    AND #3
    TAX
    LDA text_colours, X
    STA hud_colour
    LDY #5
    LDA (block), Y
    STA hud_col
    LDY #8
    LDA (block), Y
    STA hud_count
    LDA #9
    STA hud_i
.text_next
    LDA hud_count
    BEQ text_done
    LDA hud_col
    CMP #40
    BCS text_done
    DEC hud_count
    LDY hud_i
    INC hud_i
    LDA (block), Y
    CMP #32
    BCC text_blank
    CMP #127
    BCC text_char
.text_blank
    LDA #32
.text_char
    PHA
    LDY #6
    LDA (block), Y
    AND #31
    TAY
    PLA
    JSR hud_char
    INC hud_col
    JMP text_next
.text_done
    RTS
.text_colours   EQUB &00, &0F, &F0, &FF     \ a logical colour in every pixel of a MODE 1 byte

\ hud_char: character A, 32 to 126, at text column hud_col of row Y, in hud_colour on black. X not kept.
.hud_char
    SEC
    SBC #32
    STA hud_glyph           \ &C000 + 8 * (A - 32): the MOS's font
    LDA #0
    ASL hud_glyph
    ROL A
    ASL hud_glyph
    ROL A
    ASL hud_glyph
    ROL A
    ORA #&C0
    STA hud_glyph + 1
    TYA
    ASL A
    ASL A
    ASL A
    STA hud_line
    LDX #0
.hud_char_line
    TXA
    CLC
    ADC hud_line
    TAY
    LDA line_lo, Y
    STA hud_p
    LDA line_hi, Y
    STA hud_p + 1
    LDA hud_col             \ + 16 * the column
    LSR A
    LSR A
    LSR A
    LSR A
    PHA
    LDA hud_col
    ASL A
    ASL A
    ASL A
    ASL A
    CLC
    ADC hud_p
    STA hud_p
    PLA
    ADC hud_p + 1
    STA hud_p + 1
    TXA
    TAY
    LDA (hud_glyph), Y      \ the row: its left 4 pixels to the first byte, its right 4 to the second
    STA hud_x
    AND #&F0
    STA hud_tmp
    LSR A
    LSR A
    LSR A
    LSR A
    ORA hud_tmp
    AND hud_colour
    LDY #0
    STA (hud_p), Y
    LDA hud_x
    AND #&0F
    STA hud_tmp
    ASL A
    ASL A
    ASL A
    ASL A
    ORA hud_tmp
    AND hud_colour
    LDY #8
    STA (hud_p), Y
    INX
    CPX #8
    BNE hud_char_line
    RTS

\ hud_bar: tank hud_i's bar, for health A; and its x if that is 0.
.hud_bar
    TAY
    LDA bar_pixels, Y
    STA hud_n
    LDX hud_i
    LDA sprite_contrast, X
    EOR sprite_xor, X
    STA hud_colour
    TXA                     \ the line of its row, 5 + 4 * tank
    ASL A
    ASL A
    CLC
    ADC #5
    ASL A
    ASL A
    ASL A
    STA hud_line
    LDX #1                  \ lines 1 to 5 of the row
.hud_bar_line
    TXA
    CLC
    ADC hud_line
    TAY
    LDA line_lo, Y          \ column 34: + 34 * 16
    CLC
    ADC #LO(34 * 16)
    STA hud_p
    LDA line_hi, Y
    ADC #HI(34 * 16)
    STA hud_p + 1
    LDA hud_n
    STA hud_tmp
    LDY #0
.hud_bar_byte
    LDA hud_tmp             \ this byte's pixels: up to 4 of those left
    CMP #5
    BCC hud_bar_few
    LDA #4
.hud_bar_few
    STA hud_x
    LDA hud_tmp
    SEC
    SBC hud_x
    STA hud_tmp
    TXA
    PHA
    LDX hud_x
    LDA bar_byte, X
    AND hud_colour
    STA (hud_p), Y
    PLA
    TAX
    TYA
    CLC
    ADC #8
    TAY
    CPY #12 * 8
    BNE hud_bar_byte
    INX
    CPX #6
    BNE hud_bar_line
    LDA hud_n
    BNE hud_bar_done
    LDA hud_i               \ out: an x after its name
    ASL A
    ASL A
    CLC
    ADC #4
    TAY
    LDA #39
    STA hud_col
    LDA #120                \ "x"
    JMP hud_char
.hud_bar_done
    RTS
\ picture: bytes into the shadow screen, as operations from +5, until a 0:
\   1 to &7F, then that many bytes      the bytes, at the address, which moves on past them
\   &81 to &FF, then a byte             the byte, &01 to &7F times
\   &80, then an address, low byte first        the address, from here on
\ For an arena's picture, put while the sprites are stopped: it is then the screen that they keep under them.
.put_picture
    LDY #5
.picture_op
    LDA (block), Y
    BEQ picture_done
    INY
    CMP #&80
    BEQ picture_address
    BCS picture_fill
    STA hud_n                   \ copy hud_n bytes
.picture_copy
    LDA (block), Y
    INY
    STY hud_i
    LDY #0
    STA (hud_p), Y
    INC hud_p
    BNE picture_copied
    INC hud_p + 1
.picture_copied
    LDY hud_i
    DEC hud_n
    BNE picture_copy
    BEQ picture_op
.picture_fill
    AND #&7F
    STA hud_n
    LDA (block), Y
    INY
    STY hud_i
    LDY #0
.picture_fill_byte
    STA (hud_p), Y
    INC hud_p
    BNE picture_filled
    INC hud_p + 1
.picture_filled
    DEC hud_n
    BNE picture_fill_byte
    LDY hud_i
    JMP picture_op
.picture_address
    LDA (block), Y
    STA hud_p
    INY
    LDA (block), Y
    STA hud_p + 1
    INY
    JMP picture_op
.picture_done
    RTS

\ Sounds. The 32016 says what happens (a shot, a hit, a tank destroyed) and the host makes the sounds, writing the
\ sound chip itself, as the MOS does, at each field: the effects on the noise channel, from the scripts below; and the
\ engines on the three tone channels, from the tanks' own movement, with nothing sent for them. The OS is never asked
\ to play a sound meanwhile, so it leaves the chip alone.
\
\ sound: +5 what to do:
\   0 a shot, 1 a hit, 2 a tank destroyed: its effect, unless a weightier one is playing (which it would cut short)
\   3 quiet: the effect, the siren and the engines stopped (when the tanks stop)
\   4 all sound off, as quiet but for the siren's being wanted, until 5, all sound on again (as it is to begin with)
\   6 the siren, on tone channel 0, which the engines give up, until 7, the siren stopped: pips, two notes by turns,
\     coming faster and higher, an alarm counting down to the Ministry's shots
\   8 a tank destroyed by a shell: the wreck, a roar falling from a crash to a rumble, white noise clocked by tone
\     channel 2 (silent itself, the engines giving it up meanwhile) as its pitch falls; nothing cuts it short
\   9 the time up: a buzzer, two low notes a semitone apart, rasping, on tone channels 0 and 1 (the engines and the
\     siren giving them up meanwhile)
\   10 the round winding down: two notes a fifth apart, falling ever faster and fading, on the same channels
SOUND_QUIET = 3
SOUND_OFF = 4
SOUND_ON = 5
SOUND_SIREN = 6
SOUND_SIREN_OFF = 7
SOUND_WRECK = 8
SOUND_TIME_UP = 9
.sound
    LDY #5
    LDA (block), Y
    CMP #SOUND_TIME_UP
    BCC sound_not_tones
    SBC #SOUND_TIME_UP          \ 0 the buzzer, 1 the winding down
    JMP tones_start
.sound_not_tones
    CMP #SOUND_WRECK
    BNE sound_not_wreck
    JMP wreck_start
.sound_not_wreck
    CMP #SOUND_QUIET
    BCS sound_not_effect
    JMP sound_effect
.sound_not_effect
    BNE sound_not_quiet
    LDA #0
    STA siren
    JMP sounds_off
.sound_not_quiet
    CMP #SOUND_OFF
    BNE sound_not_off
    LDA #0
    STA snd_on
    JMP sounds_off
.sound_not_off
    CMP #SOUND_ON
    BNE sound_not_on
    LDA #1
    STA snd_on
    PHP
    SEI
    JSR siren_start         \ its volume again, if it wails
    PLP
    RTS
.sound_not_on
    PHP
    SEI
    CMP #SOUND_SIREN
    BNE sound_not_siren
    LDA #1
    STA siren
    STA siren_wait              \ the first pip at the next step
    LDA #SIREN_LOW
    STA siren_period
    LDA #SIREN_SLOWEST
    STA siren_gap
    LDA #SIREN_ENVELOPE_END
    STA siren_envelope
    LDA #0
    STA siren_pips
    JSR siren_start
    PLP
    RTS
.sound_not_siren
    CMP #SOUND_SIREN_OFF
    BNE sound_siren_done
    LDA siren
    BEQ sound_siren_done
    LDA #0
    STA siren
    LDA snd_on
    BEQ sound_siren_done
    LDA #&9F                \ channel 0 silent, and the engines' again
    JSR chip_write
    LDA #15
    STA eng_vol
    INC eng_choose
.sound_siren_done
    PLP
.sound_done
    RTS

\ siren_start: with interrupts off, if the siren is wanted and sound is on: channel 0 taken from its engine, silent
\ until the next pip
.siren_start
    LDA siren
    BEQ siren_start_done
    LDA snd_on
    BEQ siren_start_done
    LDA eng_tank
    BMI siren_start_free
    LDA #&FF
    STA eng_tank
    INC eng_choose          \ its tank perhaps to another channel
.siren_start_free
    LDA #&FF
    STA eng_vol
    LDA #&9F
    JMP chip_write
.siren_start_done
    RTS

\ siren_field: on the fields the engines don't take, 25 steps a second: the pip sounding a step on, its envelope; and
\ when it's time, the next pip. Each pip comes a step sooner than the last, from 20 steps (0.8 s) apart to 4 (0.16 s),
\ and higher, from about 500 Hz to 1 kHz; every other one a fourth above the rest, so that it calls dee-dah, dee-dah,
\ faster and faster
SIREN_LOW = 252                         \ the first pip's period, 4 MHz / 32 / 252: 496 Hz
SIREN_HIGH = 126                        \ the shortest: 992 Hz
SIREN_RISE = 6                          \ the period's fall each pip
SIREN_SLOWEST = 20                      \ steps between the first pips
SIREN_FASTEST = 4                       \ and the last
SIREN_ENVELOPE_END = 5                  \ siren_levels's length
.siren_field
    LDX siren_envelope          \ the pip sounding: its attenuation this step
    CPX #SIREN_ENVELOPE_END
    BCS siren_due
    LDA siren_levels, X
    ORA #&90
    JSR chip_write
    INC siren_envelope
.siren_due
    DEC siren_wait
    BNE siren_done
    LDA siren_gap               \ the next pip: sooner and higher
    STA siren_wait
    CMP #SIREN_FASTEST + 1
    BCC siren_fastest
    DEC siren_gap
.siren_fastest
    LDA siren_period
    CMP #SIREN_HIGH + SIREN_RISE
    BCC siren_highest
    SBC #SIREN_RISE
    STA siren_period
.siren_highest
    INC siren_pips
    LDA siren_pips
    LSR A
    LDA siren_period            \ every other pip a fourth up: three quarters of the period
    BCS siren_pitch
    LSR A
    LSR A
    STA siren_quarter
    LDA siren_period
    SEC
    SBC siren_quarter
.siren_pitch
    PHA                         \ 1 00 0 and the period's low 4 bits, then its high 6
    AND #15
    ORA #&80
    JSR chip_write
    PLA
    LSR A
    LSR A
    LSR A
    LSR A
    JSR chip_write
    LDA #0
    STA siren_envelope
.siren_done
    RTS
.siren_levels   EQUB 2, 2, 3, 5, 8             \ a pip's attenuation, step by step: struck, and dying quickly
.siren_envelope_end
ASSERT siren_envelope_end - siren_levels = SIREN_ENVELOPE_END
.sound_effect
    LDX snd_on
    BEQ sound_effect_off
    TAX
    LDA fx_weights, X
    PHP
    SEI
    CMP fx_weight
    BCC sound_effect_done       \ a weightier one is playing
    STA fx_weight
    LDA fx_starts, X
    STA fx_next
    LDA fx_speeds, X
    STA fx_speed
    LDA #1                      \ its first step at the next field, the noise's control written afresh
    STA fx_wait
    LDA #&FF
    STA fx_control
.sound_effect_done
    PLP
.sound_effect_off
    RTS

\ sound_field: each field, with interrupts off: the effect's next step, if it is due, and the engines
.sound_field
    LDA snd_on
    BNE sound_field_on
    RTS
.sound_field_on
    LDA wreck
    BEQ sound_field_effect
    JSR wreck_field
    JMP sound_field_engines
.sound_field_effect
    LDA fx_weight
    BEQ sound_field_engines
    DEC fx_wait
    BNE sound_field_engines
    LDA fx_speed
    STA fx_wait
    LDX fx_next
    INC fx_next
    LDA fx_data, X
    CMP #&FF
    BNE sound_field_step
    LDA #0                      \ the end: silent
    STA fx_weight
    LDA #&FF
    JSR chip_write
    JMP sound_field_engines
.sound_field_step
    PHA
    LSR A                       \ the noise's control, if it changed (writing it starts the noise afresh)
    LSR A
    LSR A
    LSR A
    CMP fx_control
    BEQ sound_field_level
    STA fx_control
    ORA #&E0
    JSR chip_write
.sound_field_level
    PLA
    AND #15
    ORA #&F0                    \ and its attenuation
    JSR chip_write
.sound_field_engines
    LDA tones
    BEQ sound_field_no_tones
    JSR tones_field
.sound_field_no_tones
    LDA siren
    BEQ sound_field_no_siren
    LDA fields
    LSR A
    BCC sound_field_no_siren    \ the odd fields: the engines take the even
    JMP siren_field
.sound_field_no_siren
    JMP engine_field

\ sounds_off: the effect stopped, and the engines; the chip silent
.sounds_off
    PHP
    SEI
    LDX #SPRITES - 1            \ no tank moving, nor moved, until a target says so
.sounds_off_still
    LDA #0
    STA eng_moving, X
    LDA #&FF
    STA eng_age, X
    DEX
    BPL sounds_off_still
    LDA #0
    STA fx_weight
    STA wreck
    STA tones
    LDA #&FF
    STA fx_control
    JSR chip_write
    JSR engines_off
    PLP
    RTS

\ The wreck. wreck_start: with sound on, the roar begun, loud, weightier than any effect, channel 2 taken
WRECK_FIELDS = 120                      \ its length
WRECK_PERIOD = 24                       \ channel 2's period to begin with: a crash; it grows by a sixteenth a field
.wreck_start
    LDX snd_on
    BEQ wreck_done
    PHP
    SEI
    LDA #4
    STA fx_weight
    LDA #WRECK_FIELDS
    STA wreck
    LDA #WRECK_PERIOD
    STA wreck_period
    LDA #0
    STA wreck_period + 1
    LDA #&FF                    \ channel 2 from its engine, silent
    STA eng_tank + 2
    STA eng_vol + 2
    STA fx_control              \ the noise's control written afresh by the next effect
    INC eng_choose
    LDA #&DF
    JSR chip_write
    JSR wreck_pitch
    LDA #&E7                    \ white noise, at channel 2's rate
    JSR chip_write
    LDA #&F0                    \ loudest
    JSR chip_write
    PLP
.wreck_done
    RTS

\ wreck_field: each field, with interrupts off, while the wreck roars: channel 2's pitch lower, the noise quieter,
\ rumbling; at the end, the noise silent and channel 2 the engines' again
.wreck_field
    DEC wreck
    BEQ wreck_end
    LDA wreck_period            \ the period, plus a sixteenth and 1, to 1023 at most
    STA wreck_step
    LDA wreck_period + 1
    STA wreck_step + 1
    LDX #4
.wreck_sixteenth
    LSR wreck_step + 1
    ROR wreck_step
    DEX
    BNE wreck_sixteenth
    SEC
    LDA wreck_period
    ADC wreck_step
    STA wreck_period
    LDA wreck_period + 1
    ADC wreck_step + 1
    STA wreck_period + 1
    CMP #4
    BCC wreck_lower
    LDA #3
    STA wreck_period + 1
    LDA #&FF
    STA wreck_period
.wreck_lower
    JSR wreck_pitch
    LDA #WRECK_FIELDS           \ the attenuation: a step each 8 fields gone, and a rumble, a step more on every
    SEC                         \ third field
    SBC wreck
    LSR A
    LSR A
    LSR A
    STA wreck_step
    LDA wreck
    AND #3
    BNE wreck_level
    INC wreck_step
.wreck_level
    LDA wreck_step
    CMP #16
    BCC wreck_write
    LDA #15
.wreck_write
    ORA #&F0
    JMP chip_write
.wreck_end
    LDA #0
    STA fx_weight
    LDA #&FF
    JSR chip_write
    INC eng_choose
    RTS

\ wreck_pitch: channel 2's period, wreck_period, to the chip: 1 10 0 and its low 4 bits, then its high 6
.wreck_pitch
    LDA wreck_period
    AND #15
    ORA #&C0
    JSR chip_write
    LDA wreck_period + 1
    STA wreck_step + 1
    LDA wreck_period
    LDX #4
.wreck_pitch_high
    LSR wreck_step + 1
    ROR A
    DEX
    BNE wreck_pitch_high
    JMP chip_write

\ The tones: the time up and the round winding down, on tone channels 0 and 1. tones_start: A 0 for the buzzer, 1
\ for the winding down; with sound on, the channels taken from the engines and the siren (which stops), and the first
\ notes sounded
HORN_FIELDS = 60                        \ the buzzer's length: 1.2 s, its last 15 fields fading
HORN_LOW = 956                          \ its notes' periods, 4 MHz / 32 / 956: 131 Hz, and 139 Hz, a semitone up
HORN_HIGH = 902
WIND_FIELDS = 130                       \ the winding down's length: 2.6 s
WIND_PERIOD = 88                        \ its upper note's period to begin with: 1.4 kHz; it grows by a 32nd and 1 a
                                        \ field, the lower note's half as long again, a fifth below
.tones_start
    LDX snd_on
    BEQ tones_start_done
    PHP
    SEI
    STA tones_kind
    LDA #0
    STA siren
    LDA #&FF                    \ channels 0 and 1 from their engines, silent
    STA eng_tank
    STA eng_tank + 1
    STA eng_vol
    STA eng_vol + 1
    INC eng_choose
    LDA tones_kind
    BNE tones_start_wind
    LDA #HORN_FIELDS
    STA tones
    LDA #LO(HORN_LOW)
    STA tones_period
    LDA #HI(HORN_LOW)
    STA tones_period + 1
    LDX #&80
    JSR tones_pitch
    LDA #LO(HORN_HIGH)
    STA tones_period
    LDA #HI(HORN_HIGH)
    STA tones_period + 1
    LDX #&A0
    JSR tones_pitch
    LDA #1
    JSR tones_level
    PLP
.tones_start_done
    RTS
.tones_start_wind
    LDA #WIND_FIELDS
    STA tones
    LDA #WIND_PERIOD
    STA tones_period
    LDA #0
    STA tones_period + 1
    JSR tones_wind_pitches
    LDA #2
    JSR tones_level
    PLP
    RTS

\ tones_field: each field, with interrupts off, while the tones sound: the buzzer steady, then fading; or the winding
\ down's notes lower and quieter; at the end, the channels silent and the engines' again
.tones_field
    DEC tones
    BEQ tones_end
    LDA tones_kind
    BNE tones_field_wind
    LDA tones                   \ the buzzer: loud to its last 15 fields, then a step quieter each field
    CMP #15
    BCC tones_field_fade
    LDA #1
    JMP tones_level
.tones_field_fade
    EOR #15                     \ 15 - fields left: 1 to 14
    JMP tones_level
.tones_field_wind
    LDA tones_period            \ the upper note's period, plus a 32nd and 1, to 1023 at most
    STA tones_step
    LDA tones_period + 1
    STA tones_step + 1
    LDX #5
.tones_32nd
    LSR tones_step + 1
    ROR tones_step
    DEX
    BNE tones_32nd
    SEC
    LDA tones_period
    ADC tones_step
    STA tones_period
    LDA tones_period + 1
    ADC tones_step + 1
    STA tones_period + 1
    CMP #4
    BCC tones_wind_lower
    LDA #3
    STA tones_period + 1
    LDA #&FF
    STA tones_period
.tones_wind_lower
    JSR tones_wind_pitches
    LDA #WIND_FIELDS            \ the attenuation: from 2, a step quieter each 10 fields gone
    SEC
    SBC tones
    LDX #0
.tones_tenths
    CMP #10
    BCC tones_tenths_done
    SBC #10
    INX
    BNE tones_tenths
.tones_tenths_done
    TXA
    CLC
    ADC #2
    CMP #16
    BCC tones_level
    LDA #15
    JMP tones_level
.tones_end
    LDA #&9F                    \ silent, and the engines' again
    JSR chip_write
    LDA #&BF
    JSR chip_write
    LDA #15
    STA eng_vol
    STA eng_vol + 1
    INC eng_choose
    RTS

\ tones_wind_pitches: the winding down's notes: channel 0 at tones_period, channel 1 at half as long again (a fifth
\ lower), to 1023 at most. tones_period kept.
.tones_wind_pitches
    LDX #&80
    JSR tones_pitch
    LDA tones_period
    PHA
    LDA tones_period + 1
    PHA
    LSR A                       \ half of it, added
    STA tones_step + 1
    LDA tones_period
    ROR A
    CLC
    ADC tones_period
    STA tones_period
    LDA tones_step + 1
    ADC tones_period + 1
    STA tones_period + 1
    CMP #4
    BCC tones_fifth
    LDA #3
    STA tones_period + 1
    LDA #&FF
    STA tones_period
.tones_fifth
    LDX #&A0
    JSR tones_pitch
    PLA
    STA tones_period + 1
    PLA
    STA tones_period
    RTS

\ tones_pitch: X the channel's command (&80 for 0, &A0 for 1), tones_period its period: 1 cc 0 and the period's low
\ 4 bits, then its high 6
.tones_pitch
    LDA tones_period
    AND #15
    STX tones_command
    ORA tones_command
    JSR chip_write
    LDA tones_period + 1
    STA tones_step + 1
    LDA tones_period
    LDX #4
.tones_pitch_high
    LSR tones_step + 1
    ROR A
    DEX
    BNE tones_pitch_high
    JMP chip_write

\ tones_level: A the attenuation of both channels (0 loudest, 15 silent)
.tones_level
    PHA
    ORA #&90
    JSR chip_write
    PLA
    ORA #&B0
    JMP chip_write

\ sound_init: nothing playing, no tank moving
.sound_init
    JMP sounds_off

\ The effects: each a script, a byte a step: the noise's control in the high 4 bits (4, 5, 6: white noise, high,
\ middle and low; 0, 1, 2: periodic noise, a buzz), and its attenuation in the low 4 (0 loudest, 15 silent); &FF its
\ end. Each step lasts the effect's speed, in fields.
\ Each effect: its script, the fields a step, and its weight
.fx_starts      EQUB fx_shot - fx_data, fx_hit - fx_data, fx_boom - fx_data
.fx_speeds      EQUB 1, 2, 3
.fx_weights     EQUB 1, 2, 3
.fx_data
.fx_shot        EQUB &42, &44, &55, &57, &69, &6B, &6D, &FF                 \ a crack, and its echo falling away
.fx_hit         EQUB &50, &41, &62, &53, &64, &65, &66, &67, &68, &69, &6A, &6B, &6C, &6D, &6E, &FF
.fx_boom        EQUB &60, &60, &60, &61, &61, &62, &62, &63, &63, &64, &65, &66, &67, &68, &69, &6A
                EQUB &6B, &6C, &6D, &6E, &FF                                \ a roar, dying down
.fx_weight      EQUB 0                  \ the effect playing's weight, 0 if none
.fx_next        EQUB 0                  \ its next step, in fx_data
.fx_speed       EQUB 1
.fx_wait        EQUB 0                  \ fields to its next step
.fx_control     EQUB &FF                \ the noise's control as written, or &FF
.snd_on         EQUB 1                  \ sound on at all
.wreck          EQUB 0                  \ fields left of the wreck's roar, 0 if none
.wreck_period   EQUW 0                  \ channel 2's period meanwhile
.wreck_step     EQUW 0
.tones          EQUB 0                  \ fields left of the tones, 0 if none
.tones_kind     EQUB 0                  \ 0 the buzzer, 1 the winding down
.tones_period   EQUW 0
.tones_step     EQUW 0
.tones_command  EQUB 0
.siren          EQUB 0                  \ the siren wanted
.siren_period   EQUB SIREN_LOW              \ the pips' period now
.siren_gap      EQUB SIREN_SLOWEST          \ steps between pips now
.siren_wait     EQUB 1                      \ steps to the next pip
.siren_envelope EQUB SIREN_ENVELOPE_END     \ the pip's step in siren_levels, or past them between pips
.siren_pips     EQUB 0                      \ pips so far
.siren_quarter  EQUB 0
.target_bank    EQUB 0                  \ targets: 32 for the bullets from 32, else 0

\ The engines: the three tanks that moved most recently each rumble on a tone channel: each tank at its own low pitch,
\ so that two or three beat, its volume pulsed in an engine's chug, fading as it stops.
ENGINE_LINGER = 6                       \ steps (2 fields each) an engine sounds on after its tank stops, fading
ENGINE_LOUD = 8                         \ the attenuation of an engine at its loudest (0 loudest, 15 off)
ENGINES = 3

\ engine_field: each field, with interrupts off, and its work each other field. A tank's engine runs while its latest
\ target moved it, in place or in its hull's angle (its turret alone doesn't move it), as targets notes in eng_moving:
\ not only while it glides there, but on after it arrives, until a target says it stopped. Every tank has a target
\ each tick, so the engines run on while the 32016 is slow to send the next (collecting its garbage, say), and the
\ pause is less noticed.
.engine_field
    LDA fields                  \ every other field: the chug's step
    LSR A
    BCC engine_step
    RTS
.engine_step
    LDX #SPRITES - 1
.engine_age
    LDA eng_moving, X           \ as targets found it
    BEQ engine_still
    LDA eng_age, X
    BEQ engine_aged
    LDA #0                      \ starting to move: the channels to be chosen again
    STA eng_age, X
    INC eng_choose
    BNE engine_aged
.engine_still
    LDA eng_age, X
    CMP #&FF
    BEQ engine_aged
    INC eng_age, X
    CMP #ENGINE_LINGER          \ just past its fade: the channels to be chosen again
    BNE engine_aged
    INC eng_choose
.engine_aged
    DEX
    BPL engine_age
    LDA eng_choose              \ only when a tank started or finished fading: the choosing takes time
    BNE engine_choose
    JMP engine_assigned
.engine_choose
    LDA #0
    STA eng_choose
    LDA #ENGINES
    STA eng_tries
.engine_assign                  \ the freshest tank without a channel, for the stalest channel, if fresher
    LDA #ENGINE_LINGER + 1
    STA eng_best_age
    LDA #&FF
    STA eng_best
    LDX #SPRITES - 1
.engine_candidate
    LDA eng_age, X
    CMP eng_best_age
    BCS engine_candidate_next
    TXA
    CMP eng_tank
    BEQ engine_candidate_next
    CMP eng_tank + 1
    BEQ engine_candidate_next
    CMP eng_tank + 2
    BEQ engine_candidate_next
    STX eng_best
    LDA eng_age, X
    STA eng_best_age
.engine_candidate_next
    DEX
    BPL engine_candidate
    LDA eng_best
    BMI engine_assigned
    LDA #0
    STA eng_worst_age
    LDA #&FF
    STA eng_worst
    LDY #0
.engine_channel_age
    JSR channel_taken           \ channel 0 the siren's while it wails, 2 the wreck's while it roars
    BNE engine_channel_next
    LDA #&FF                    \ a free channel is stalest of all
    LDX eng_tank, Y
    BMI engine_channel_aged
    LDA eng_age, X
.engine_channel_aged
    CMP eng_worst_age
    BCC engine_channel_next
    BEQ engine_channel_next     \ the first of the stalest
    STA eng_worst_age
    STY eng_worst
.engine_channel_next
    INY
    CPY #ENGINES
    BNE engine_channel_age
    LDY eng_worst
    BMI engine_assigned
    LDA eng_best_age
    CMP eng_worst_age
    BCS engine_assigned
    LDX eng_best                \ channel Y to tank X: its pitch
    TXA
    STA eng_tank, Y
    LDA #&FF
    STA eng_vol, Y
    TYA
    ASL A
    ASL A
    ASL A
    ASL A
    ASL A
    ORA eng_period_lo, X        \ 1 cc 0 and the period's low 4 bits, then its high 6
    ORA #&80
    JSR chip_write
    LDA eng_period_hi, X
    JSR chip_write
    DEC eng_tries
    BEQ engine_assigned
    JMP engine_assign
.engine_assigned
    LDY #0                      \ each channel's volume
.engine_volume
    JSR channel_taken
    BNE engine_volume_next
    LDA #15
    LDX eng_tank, Y
    BMI engine_set
    LDA eng_age, X
    CMP #ENGINE_LINGER + 1
    BCC engine_running
    LDA #&FF                    \ stopped long enough: the channel free
    STA eng_tank, Y
    LDA #15
    BNE engine_set
.engine_running
    LSR A                       \ fading: a step quieter each 4 fields still
    CLC
    ADC #ENGINE_LOUD
    STA eng_level
    LDA fields                  \ and the chug, a step each 2 fields, each tank in its own phase
    LSR A
    STX eng_phase
    CLC
    ADC eng_phase
    AND #3
    TAX
    LDA eng_chug, X
    CLC
    ADC eng_level
    CMP #16
    BCC engine_set
    LDA #15
.engine_set
    CMP eng_vol, Y
    BEQ engine_volume_next
    STA eng_vol, Y
    STA eng_level
    TYA                         \ 1 cc 1 and the attenuation
    ASL A
    ASL A
    ASL A
    ASL A
    ASL A
    ORA #&90
    ORA eng_level
    JSR chip_write
.engine_volume_next
    INY
    CPY #ENGINES
    BNE engine_volume
    RTS

\ channel_taken: Y a tone channel: not equal (Z clear) if the siren, the wreck or the tones have it. X and Y kept.
.channel_taken
    CPY #2
    BCS channel_taken_2
    LDA tones                   \ 0 and 1 the tones' while they sound
    BNE channel_taken_done
    CPY #0
    BNE channel_taken_not
    LDA siren
.channel_taken_done
    RTS
.channel_taken_2
    CPY #2
    BNE channel_taken_not
    LDA wreck
    RTS
.channel_taken_not
    LDA #0
    RTS

\ engines_off: every engine silenced, and its channel free
.engines_off
    INC eng_choose              \ and chosen again when the tanks move
    LDY #ENGINES - 1
.engines_off_loop
    LDA #&FF
    STA eng_tank, Y
    LDA #15
    STA eng_vol, Y
    TYA
    ASL A
    ASL A
    ASL A
    ASL A
    ASL A
    ORA #&9F
    JSR chip_write
    DEY
    BPL engines_off_loop
    RTS

\ chip_write: A to the sound chip, as the MOS writes it: through the slow bus, the write enable pulsed low. X and Y
\ kept.
.chip_write
    PHP
    SEI
    PHA
    LDA #&FF
    STA SYSTEM_VIA_DDRA
    PLA
    STA SYSTEM_VIA_ORA_NH
    LDA #0
    STA SYSTEM_VIA_ORB
    PHA                         \ the chip takes 8 microseconds or so
    PLA
    PHA
    PLA
    NOP
    NOP
    LDA #8
    STA SYSTEM_VIA_ORB
    PLP
    RTS

\ Each tank's engine: its tone's period (the chip's 10 bits, 4 MHz / 32 / period: about 122 to 134 Hz), as the low
\ 4 bits and the high 6
.eng_period_lo  EQUB 1016 AND 15, 948 AND 15, 984 AND 15, 1000 AND 15, 964 AND 15, 932 AND 15
.eng_period_hi  EQUB 1016 DIV 16, 948 DIV 16, 984 DIV 16, 1000 DIV 16, 964 DIV 16, 932 DIV 16
.eng_chug       EQUB 0, 5, 2, 5         \ the attenuation added, step by step: loud, off, half, off
.eng_moving     SKIP SPRITES            \ whether each tank's present target moves it (not 0), or turns it only
.eng_phase      EQUB 0
.eng_age        SKIP SPRITES            \ steps (2 fields each) since each tank moved, to 255
.eng_tank       EQUB &FF, &FF, &FF      \ each channel's tank, or &FF
.eng_vol        EQUB &FF, &FF, &FF      \ each channel's attenuation as written, or &FF if not known
.eng_tries      EQUB 0
.eng_choose     EQUB 0                  \ not 0: a tank started or finished fading, so channels to be chosen
.eng_best       EQUB 0
.eng_best_age   EQUB 0
.eng_worst      EQUB 0
.eng_worst_age  EQUB 0
.eng_level      EQUB 0

.high_end
ASSERT high_end <= &B000


SAVE "sprites.bin", entry, high_end

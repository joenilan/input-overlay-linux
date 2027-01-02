set -euo pipefail
unset BLOOD_OVERLAY_MODE
if [[ ${TIMED_TEST:-} == 1 ]]; then export LOOPBACK_TEST=1; fi
[[ ${REVIEW_TEST:-} != 1 || ${LOOPBACK_TEST:-} != 1 ]] || exit 2
[[ ${PRIVATE_OVERLAY_TEST:-} == 1 ]]
if [[ ${LOOPBACK_TEST:-} == 1 ]]; then
    export BLOOD_OVERLAY_MODE=loopback
    python3 -u tests/receiver.py &
    receiver=$!
    for i in $(seq 1 50); do [[ -e "$HOME/ready" ]] && break; sleep .05; done
    test -e "$HOME/ready"
fi
if [[ ${REVIEW_TEST:-} == 1 ]]; then
    export BLOOD_OVERLAY_MODE=live
fi
if [[ ${FIELD_TEST:-} == 1 ]]; then
    export BLOOD_OVERLAY_MODE=live
    xmodmap -e 'keycode 200 = U65E5' -e 'keycode 201 = U672C'
fi
build/input-overlay >build/window.log 2>&1 &
pid=$!
trap 'kill "$pid" ${receiver:+"$receiver"} 2>/dev/null || true' EXIT
for i in $(seq 1 60); do if win=$(build/window); then break; fi; sleep .1; done
test -n "$win"
click(){ build/window "$@"; sleep .35; }
shot(){ import -window "$win" "build/$1.png"; }
# Check the rendered control, not just whether XTest delivered an event.
expect_fill(){
    local actual
    actual=$(magick "build/$1.png" -format "%[hex:p{$2,$3}]" info:)
    [[ $actual == "$4" ]] || { echo "$1: expected $4 at $2,$3, got $actual" >&2; exit 1; }
}
expect_counter_change(){
    local region=$1 start end
    start=$(magick build/early.png -crop "$region" +repage -format '%#' info:)
    end=$(magick build/active.png -crop "$region" +repage -format '%#' info:)
    [[ $start != "$end" ]] || { echo "$2 event count did not update" >&2; exit 1; }
}
# Enter the optional dashboard before exercising its controls.
for i in {1..50}; do
    shot home
    if [[ $(magick build/home.png -format '%[hex:p{32,102}]' info:) == A99CF4 ]]; then break; fi
    sleep .1
done
if [[ ${FIELD_TEST:-} == 1 ]]; then
    # Only edit preferences on a private display. Never start capture.
    click 272 66
    for xy in '90 120' '392 120' '100 211'; do
        click $xy
        click select-all
        case $xy in
            90*) click 127.0.0.2 ;;
            392*) click 16901 ;;
            *) click japanese ;;
        esac
    done
    click 433 407
    shot japanese
    # The wire name accepts only ASCII. Rejection must leave Settings editable.
    prefs="$HOME/input-overlay-blood/receiver"
    test ! -s "$prefs"
    test "$(magick build/japanese.png -format %h info:)" = 292
    click 100 211
    click select-all
    click studio
    click 433 407
    grep -Fq '127.0.0.2|16901|studio|' "$prefs"
    click close
    wait "$pid"
    trap - EXIT
    echo 'Address, port, Japanese name validation and ASCII correction passed.'
    exit
fi
click 350 66
for i in {1..50}; do
    shot initial
    if [[ $(magick build/initial.png -format '%[hex:p{17,300}]' info:) == A99CF4 ]]; then break; fi
    sleep .1
done
expect_fill initial 17 300 A99CF4
if [[ ${REVIEW_TEST:-} == 1 ]]; then
    # Only visit the device selection page. Never confirm.
    click 60 376
    click 111 120
    click 127.0.0.1
    click 45 300
    click Left
    shot profile
    click 433 407
    grep -Fxq '127.0.0.1|16899|linux-gaming|modern|both|v2' "$HOME/input-overlay-blood/receiver"
    click 60 376
    shot selection
    click close
    click 443 376
    wait "$pid"
    trap - EXIT
    exit
fi
if [[ ${LOOPBACK_TEST:-} == 1 ]]; then
    if [[ ${TIMED_TEST:-} == 1 ]]; then
        click 60 376
        shot timed-review
        click 314 407
        shot timed-warning
        click Tab
        click Return
        shot countdown
        # Keyboard approval moves focus to Cancel test (white outline, focused red).
        expect_fill countdown 10 300 FFFFFF
        expect_fill countdown 17 300 C84B5D
        click 60 376
        sleep 5
        shot cancelled
        expect_fill cancelled 17 300 A99CF4
        click 60 376
        click 314 407
        click Tab
        python3 -c 'import time; print(time.monotonic())' >"$HOME/armed"
        click Return
        for i in {1..90}; do [[ -e "$HOME/passed" ]] && break; sleep .1; done
        test -e "$HOME/passed"
        sleep 3
        shot timed-active
        expect_fill timed-active 435 122 91D7BA
        wait "$receiver"
        test -e "$HOME/finished"
        shot timed-done
        expect_fill timed-done 17 300 A99CF4
        click close
        wait "$pid"
        trap - EXIT
        exit
    fi
    for x in 42 98 167; do
        click 438 312
        click "$x" 300
        click 433 407
        click 60 376
        shot review
        test ! -e "$HOME/passed"
        click 433 407
        shot warning
        if [[ $x == 42 ]]; then
            click Escape
            shot escaped
            test ! -e "$HOME/passed"
            click 433 407
        fi
        click Tab
        click Return
        shot opening
        for i in $(seq 1 60); do [[ -e "$HOME/passed" ]] && break; sleep .1; done
        sleep 1.2
        shot loopback
        test -e "$HOME/passed"
        # The latest activity bar should render after the first one-second sample.
        expect_fill loopback 435 122 91D7BA
        if [[ $x != 167 ]]; then click 60 376; else click close; fi
        rm "$HOME/passed"
    done
    wait "$pid"
    wait "$receiver"
    trap - EXIT
    exit
fi
shot off
click 200 235
shot disabled
expect_fill disabled 198 192 0B0B0C
click 200 235
click 438 312
shot settings
expect_fill settings 408 262 A99CF4
click 167 300
click 433 407
click 60 376
sleep 3
shot early
sleep 13
shot active
expect_fill active 17 300 C44053
expect_fill active 435 122 91D7BA
expect_counter_change 160x18+20+192 Keyboard
expect_counter_change 160x18+244+192 Mouse
click 60 376
shot stopped
expect_fill stopped 17 300 A99CF4
click close
wait "$pid"
trap - EXIT

// 最後の1席への2件の申し込み（第4章の例）
enum Progress { Start, Checked, Booked }
abstract sig Guest { var state: one Progress }
one sig A, B extends Guest {}

pred seatLeft { no g: Guest | g.state = Booked }
pred others[g: Guest] {
  all h: Guest - g | h.state' = h.state
}
pred init { all g: Guest | g.state = Start }
pred stay { all g: Guest | g.state' = g.state }

// 修正する前の設計: 残席の確認と予約の確定が別の操作
pred checkSeat[g: Guest] {
  g.state = Start and seatLeft
  g.state' = Checked and others[g]
}
pred confirm[g: Guest] {
  g.state = Checked
  g.state' = Booked and others[g]
}
// 修正した設計: 残席の確認と予約の確定が1つの操作
pred reserve[g: Guest] {
  g.state = Start and seatLeft
  g.state' = Booked and others[g]
}

pred noOverbooking { lone g: Guest | g.state = Booked }

// 最初の状態から、上で定義した操作だけが続く
// （check と run の両方で使う）
pred beforeSteps {
  init and always (
    stay or some g: Guest | checkSeat[g] or confirm[g]
  )
}
pred afterSteps {
  init and always (stay or some g: Guest | reserve[g])
}

assert Before { beforeSteps implies always noOverbooking }
assert Fixed { afterSteps implies always noOverbooking }
beforeFix: check Before for 5 steps
afterFix: check Fixed for 5 steps
// どちらの設計でも、予約が1件確定する進み方があることの確認
beforeBooks: run {
  beforeSteps
  eventually some g: Guest | g.state = Booked
} for 5 steps
afterBooks: run {
  afterSteps
  eventually some g: Guest | g.state = Booked
} for 5 steps

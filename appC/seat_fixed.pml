/* 修正した設計: 残席の確認と予約の確定が1つの操作（第4章の例） */
byte booked = 0;

active [2] proctype Guest() {
  atomic {
    if
    :: booked < 1 ->          /* 残席の確認 */
       booked = booked + 1;   /* 予約の確定 */
       assert(booked <= 1)
    :: else -> skip           /* 満席 */
    fi
  }
}

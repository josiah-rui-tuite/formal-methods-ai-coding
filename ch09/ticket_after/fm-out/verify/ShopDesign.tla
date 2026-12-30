---- MODULE ShopDesign ----
\* 作業5で追加し、作業8で直した設計（作業7の後の確認で設計者が承認した変更）に合わせた。design.md の「申し込みの処理」の手順のとおりに書いたモデル。
\* - 申し込みは、それぞれ別のスレッドで処理する（設計の構成）。スレッドの番号の集合が Threads で、1つのスレッドが1つの申し込みを処理する。
\* - 手順1から手順4は1つのトランザクションで行い、SQLite では BEGIN IMMEDIATE で始める（設計）。BEGIN IMMEDIATE は書き込みの排他を取り、
\*   同時に排他を持つ接続は1つだけなので、変数 lock（排他を持つスレッドの番号。0は誰も持たない）で表した。
\*   手順1〜4はそれぞれ別の操作のまま残し、排他を持つスレッドだけが進めるとした。排他を持たないスレッドの読み取りは記録を変えないので、モデルに入れない。
\* - 手順1は、その会員の予約済みの枚数の合計に申し込みの枚数を足して2枚と比べる（設計。作業5の後の確認の答え1の (b)）。
\* - 断るときは、予約を記録せずにトランザクションを終え、排他を返す（設計）。
\* - BEGIN IMMEDIATE が待ち時間を超えて失敗する場合などの失敗、時間切れ、再送は調べない（作業5の後の確認の答え3）。
\* - 手順3（支払額の計算）は、共有する値を読み書きしないので、手順を進めるだけにした。支払額は verify/Payment.dfy で調べる。
\* - 会員の登録はこのシステムの外で行う（設計に記述が無い）。Register は、外で会員が増えることを表す。
\* - 申し込みの処理は、ログイン済みの会員の番号を受け取る（設計）ので、Receive は会員の番号だけを受け取る。
\* - 枚数の入力は1以上の整数（設計）。手順1で断る場合も調べるため、1から3までとした。0以下は入力の誤りで、記録を変えないので含めない。
EXTENDS Integers, Sequences, TLC

CONSTANTS People, Cap, Threads
VARIABLES members, rows, pc, who, qty, seen, lock
vars == <<members, rows, pc, who, qty, seen, lock>>

\* ---- 確認済みの条件（verify/Shop.tla と同じ文） ----

RECURSIVE SumOver(_, _)
SumOver(h, S) == IF S = {} THEN 0
                 ELSE LET x == CHOOSE y \in S : TRUE IN h[x] + SumOver(h, S \ {x})

\* T1 チケットを持つ人は会員だけ（要件2の前半）
MembersOnly(m, h) == \A p \in DOMAIN h : h[p] > 0 => p \in m

\* T2 予約した枚数の合計は、定員を超えない（要件5）
WithinCap(h, cap) == SumOver(h, DOMAIN h) <= cap

\* T3 申し込んだ後の取り消しは受け付けない。どの人の枚数も減らない（要件1の後半）
NoCancel(h, h2) == \A p \in DOMAIN h : h2[p] >= h[p]

\* T4 1人が持つ枚数の合計は2枚以下（要件3、解釈B）
PerPersonLimit(h) == \A p \in DOMAIN h : h[p] <= 2

\* ---- reservations の行から人ごとの枚数を求める（examples/ShopDesignCondExamples.tla と同じ文） ----

RECURSIVE SumRows(_, _)
SumRows(r, p) == IF r = <<>> THEN 0
                 ELSE (IF Head(r).m = p THEN Head(r).q ELSE 0) + SumRows(Tail(r), p)

HeldOf(r, P) == [p \in P |-> SumRows(r, p)]

RECURSIVE RowTotal(_)
RowTotal(r) == IF r = <<>> THEN 0 ELSE Head(r).q + RowTotal(Tail(r))

Held == HeldOf(rows, People)

\* ---- 設計の手順 ----

\* rows は reservations の行の並び。行は [m |-> 会員の番号, q |-> 枚数]
\* pc[t] はスレッド t の位置: "idle"（申し込みを受け取る前）、"begin"（トランザクションを始める前）、
\* "s1"〜"s4"（その手順の前）、"rejected"（断った）、"done"（確定した）
Init == /\ members = {}
        /\ rows = <<>>
        /\ pc = [t \in Threads |-> "idle"]
        /\ who = [t \in Threads |-> 0]
        /\ qty = [t \in Threads |-> 0]
        /\ seen = [t \in Threads |-> 0]
        /\ lock = 0

\* システムの外で会員が登録される（要件2の後半。1人に1つ）
Register(p) == /\ p \notin members
               /\ members' = members \cup {p}
               /\ UNCHANGED <<rows, pc, who, qty, seen, lock>>

\* 申し込みを受け取る。入力は会員の番号と枚数（クーポンの額は支払額だけに使うので、モデルには入れない）
Receive(t, p, n) == /\ pc[t] = "idle"
                    /\ p \in members
                    /\ pc' = [pc EXCEPT ![t] = "begin"]
                    /\ who' = [who EXCEPT ![t] = p]
                    /\ qty' = [qty EXCEPT ![t] = n]
                    /\ UNCHANGED <<members, rows, seen, lock>>

\* BEGIN IMMEDIATE でトランザクションを始める。ほかのスレッドが排他を持つ間は待つ
Begin(t) == /\ pc[t] = "begin"
            /\ lock = 0
            /\ lock' = t
            /\ pc' = [pc EXCEPT ![t] = "s1"]
            /\ UNCHANGED <<members, rows, who, qty, seen>>

\* 手順1 reservations を読んで、その会員の予約済みの枚数の合計を求め、申し込みの枚数を足して2枚以下か確かめる。
\* 超えていれば、記録せずにトランザクションを終えて断る
Step1(t) == /\ pc[t] = "s1"
            /\ lock = t
            /\ IF SumRows(rows, who[t]) + qty[t] <= 2
               THEN /\ pc' = [pc EXCEPT ![t] = "s2"]
                    /\ UNCHANGED lock
               ELSE /\ pc' = [pc EXCEPT ![t] = "rejected"]
                    /\ lock' = 0
            /\ UNCHANGED <<members, rows, who, qty, seen>>

\* 手順2 reservations を読んで残席を求め、残席が枚数以上であることを確認する。
\* 足りなければ、記録せずにトランザクションを終えて断る
Step2(t) == /\ pc[t] = "s2"
            /\ lock = t
            /\ LET r == Cap - RowTotal(rows) IN
                 /\ seen' = [seen EXCEPT ![t] = r]
                 /\ IF r >= qty[t]
                    THEN /\ pc' = [pc EXCEPT ![t] = "s3"]
                         /\ UNCHANGED lock
                    ELSE /\ pc' = [pc EXCEPT ![t] = "rejected"]
                         /\ lock' = 0
            /\ UNCHANGED <<members, rows, who, qty>>

\* 手順3 支払額を計算する（共有する値を読み書きしない）
Step3(t) == /\ pc[t] = "s3"
            /\ lock = t
            /\ pc' = [pc EXCEPT ![t] = "s4"]
            /\ UNCHANGED <<members, rows, who, qty, seen, lock>>

\* 手順4 reservations に1行を追加して、トランザクションを確定する（排他を返す）
Step4(t) == /\ pc[t] = "s4"
            /\ lock = t
            /\ rows' = Append(rows, [m |-> who[t], q |-> qty[t]])
            /\ pc' = [pc EXCEPT ![t] = "done"]
            /\ lock' = 0
            /\ UNCHANGED <<members, who, qty, seen>>

Next == \/ \E p \in People : Register(p)
        \/ \E t \in Threads : \/ \E p \in People, n \in 1..3 : Receive(t, p, n)
                              \/ Begin(t)
                              \/ Step1(t) \/ Step2(t) \/ Step3(t) \/ Step4(t)

Spec == Init /\ [][Next]_vars
====

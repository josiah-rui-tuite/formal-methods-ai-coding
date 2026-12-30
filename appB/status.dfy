datatype Status = Waiting | Approved | Rejected

function Label(s: Status): string
{
  match s
  case Waiting => "waiting"
  case Approved => "approved"
  case Rejected => "rejected"
}

// Dafny の証明が制限時間内に終わらない例
lemma NoCubeSum(x: nat, y: nat, z: nat)
  requires x > 0 && y > 0 && z > 0
  ensures x * x * x + y * y * y != z * z * z
{
}

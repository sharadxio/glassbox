-- Glassbox/Semantics.lean
-- Composition: when agent A calls agent B, the effective op set is the union.
import Glassbox.Core

/-- The composed op set of two agents. -/
def composeOps (opsA opsB : List Op) : List Op := opsA ++ opsB

/-- If both agents are individually safe under the same policy,
    their composition is safe. -/
theorem compose_safe (p : Policy) (opsA opsB : List Op)
    (hA : Safe p opsA) (hB : Safe p opsB) : Safe p (composeOps opsA opsB) := by
  intro o ho
  simp [composeOps] at ho
  cases ho with
  | inl h => exact hA o h
  | inr h => exact hB o h

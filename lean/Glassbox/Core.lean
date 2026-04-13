-- Glassbox/Core.lean
-- The minimal trusted kernel for non-exfiltration proofs.
-- All types are finite and String-keyed; decidability of Safe follows from
-- decidable membership on List String.

/-- A single I/O operation performed by an agent. -/
inductive Op where
  | read  : String → Op   -- SDK read(Resource)
  | write : String → Op   -- SDK write(Resource)
  | fetch : String → Op   -- SDK fetch(Url)
  | call  : String → Op   -- SDK call_tool(ToolId, _)
  deriving DecidableEq, Repr

/-- The declared capability policy for an agent. -/
structure Policy where
  reads   : List String
  writes  : List String
  fetches : List String
  calls   : List String
  deriving Repr

/-- Is a single op permitted by the policy? -/
def opAllowed (p : Policy) : Op → Bool
  | .read  s => decide (s ∈ p.reads)
  | .write s => decide (s ∈ p.writes)
  | .fetch s => decide (s ∈ p.fetches)
  | .call  s => decide (s ∈ p.calls)

/-- Safety: every op in the list is allowed by the policy. -/
def Safe (p : Policy) (ops : List Op) : Prop :=
  ∀ o ∈ ops, opAllowed p o = true

/-- Safe is decidable for concrete lists — `by decide` closes it. -/
instance (p : Policy) (ops : List Op) : Decidable (Safe p ops) :=
  inferInstanceAs (Decidable (∀ o ∈ ops, opAllowed p o = true))

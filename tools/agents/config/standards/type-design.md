# Type Design

Types carry their weight when they make correct states easy to construct,
incorrect states impossible to represent, and function signatures readable
as a description of the domain.

## Must

**External data is parsed into domain types at the boundary.**
Raw inputs — API responses, CLI arguments, environment variables, file
contents — are converted into domain types at the point of entry. Primitives
don't leak inward. Validation is a side effect of parsing, not a separate step.

**Primitives are not used where domain types express intent more clearly.**
A user ID is not an int. An email is not a str. A status is not a bool. Where
a primitive would require a comment to explain its meaning, a named type is
used instead. The idiomatic form is a newtype or wrapper whose only
construction path validates or parses the value — the type itself becomes
proof of validity, and callers cannot construct an invalid instance directly.

**Invalid states are unrepresentable.**
Types are structured so the compiler or runtime rejects invalid combinations.
Mutually exclusive flags become enums or union types. Optional fields are
expressed in types, not checked at runtime. A value that has been validated
has a different type than one that hasn't.

**A domain type's equality is the domain's equality.**
Two values the domain treats as the same thing compare equal, and two it
treats as different do not. Examples include a login the provider matches
without regard to case, an email address whose domain part ignores case, and a
hostname with or without its trailing dot. A type gets there in one of two
ways. It can normalize the value when it parses it, keeping the original
spelling beside the normalized form where that spelling is still shown, so the
equality the language derives is right. Or it can define equality, hashing and
any ordering together by the domain's rule, so a map or a set agrees with
`==`. A wrapper that derives byte equality over a login matched without case
reads one account as two, and the wrapper makes the wrong comparison look
checked. Normalizing a value the domain matches exactly, such as a token or a
case-sensitive path, reads two things as one. Where the code does not show the
domain's rule, the type states it beside its definition, with its source.

**A decision made from several conditions is made by one pure function, from a snapshot of those
conditions to an outcome type that names every case.**
The code that acts on the outcome decides nothing of its own. A mode, a lifecycle or a reason a
thing did not happen is a variant of that outcome, not a combination of booleans, `Option`s read as
state and early returns spread across handlers. Scattered guards let combinations nobody listed
reach the code that acts, and leave each one to be found in production; one function over an
explicit type names every case where a test, a property test or the compiler can check it.

## Should

**Functions transform types rather than return what they received.**
A function that does meaningful work produces a more specific or different type
than its input. Returning the same type signals that the function's effect is
invisible to the type system — a missed opportunity to encode what changed.

**State transitions are encoded in types.**
When an entity moves through states — unconnected → connected, draft →
published — each state is a distinct type. Operations valid only in a given
state belong only to that type. Invalid transitions are rejected at compile
time, not discovered at runtime.

**Type annotations are complete.**
All function signatures are annotated. There are no implicit or inferred types
at public boundaries. A reader can understand a function's contract without
reading its body.

## Consider

**Pure logic is separated from I/O.**
Code that doesn't require I/O is extracted from code that does. This expands
the surface area that can be tested without mocks or fixtures, and makes
type-level reasoning easier.

## In scope

- Type and struct definitions
- Function signatures
- API boundary types

## Out of scope

- Types generated from external schemas (protobuf, OpenAPI)
- Test types simplified for readability

python mini projects 

Title: Chianti: A Tool for Change Impact Analysis of Java Programs
Authors: Xiaoxia Ren, Fenil Shah, Frank Tip, Barbara G. Ryder, Ophelia Chesley
Published in: ACM OOPSLA 2004 (Object-Oriented Programming, Systems, Languages, and Applications)
Citations: 600+ citations (The landmark paper in Change Impact Analysis)

Atomic Change Extraction: Chianti pioneered the concept of breaking down raw textual code changes into atomic changes on programmatic symbols (e.g., added/modified methods, functions, and classes).

Call Graph Propagation: It constructs a static call graph and propagates the changed symbols along invocation edges to determine the blast radius (which callers and tests are affected).

In this project: RippleGraph implements this exact pipeline:
diff_parser.py extracts the raw changes.

symbol_mapper.py isolates the atomic symbol changes (methods, functions, classes).
impact_analyzer.py traverses the call graph using Breadth-First Search (BFS) to identify 1-hop direct and multi-hop transitive impacts.

How the Chianti Algorithm Works
Step 1: Decomposing Diffs into "Atomic Changes"

Instead of treating changes as raw text strings (+ and - lines), Chianti parses the AST (Abstract Syntax Tree) of both versions and decomposes the diff into a formal set of atomic changes:

AM / DM (Added / Deleted Method)
CM (Changed Method): The method signature or body was edited.
AF / DF (Added / Deleted Field)
AC / DC (Added / Deleted Class)

Chianti established that atomic changes have prerequisite dependencies. For example:
A Changed Method (CM)
→
depends on the existence of that Method/Class
.
A Changed Method (CM)→depends on the existence of that Method/Class.

Step 2: Call Graph Construction

Chianti builds a directed call graph 
𝐺
=
(
𝑉
,
𝐸
)
G=(V,E) where:

Vertices (
𝑉
V): Methods, constructors, and entry points.
Edges (
𝐸
E): Method call invocations (
𝑚
1
→
𝑚
2
m
1
	​

→m
2
	​

 indicates 
𝑚
1
m
1
	​

 calls 
𝑚
2
m
2
	​

).
Step 3: Determining the Blast Radius (Reachability)

Chianti applies static and dynamic reachability analysis:

Affected Entities: A caller method or test 
𝑡
t is classified as affected if its execution path reaches or invokes any atomic change:
Affected
(
𝑡
)
⟺
∃
𝑚
∈
ExecutionTrace
(
𝑡
)
 such that 
𝑚
∈
AtomicChanges
Affected(t)⟺∃m∈ExecutionTrace(t) such that m∈AtomicChanges
Affecting Changes: Conversely, for any affected component, Chianti outputs the exact minimal subset of atomic changes responsible for triggering it.
4. Key Findings from the Empirical Evaluation

The authors implemented Chianti as an Eclipse IDE plugin and evaluated it on real-world CVS history from the Daikon project (a popular invariant detection system developed at MIT):

Precision of Impact Slices:
Even when a commit affected 40% of the unit tests in the suite, Chianti showed that any individual failing test was sensitive to less than 2% to 5% of the total atomic changes in the commit.

Debugging Efficiency:
Instead of forcing developers to hunt through hundreds of changed lines across 20 files, Chianti isolated the 2 or 3 modified methods that could have caused the specific failure.

yakub - ui and research 
prakhar - backend n research
rishabh - graphs and study 
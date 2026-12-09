Project: ReviewPilot
Local-first · AI-assisted · Human-controlled · GitHub-integrated PR review workstation
1. Feature inventory
I've divided the features into modules. I've included everything you mentioned and additional features that I believe will be important when building this system.
A. PR management and workspace
1. Add a GitHub PR URL through an input box.
2. Automatically extract repository name, PR number, title, author, and metadata.
3. Fetch PR information, descriptions, commits, changed files, and diffs.
4. Create a separate review ticket for every PR.
5. Maintain multiple PR review tickets simultaneously.
6. Assign custom priority labels such as Urgent, High, Standard, and Low.
7. Create custom labels for categorizing PRs.
8. Filter PR tickets by priority, status, repository, author, and labels.
9. Sort tickets by creation date, last activity, priority, or review progress.
10. Track review status: Not Started, Understanding, Reviewing, Waiting, Completed.
11. Resume an unfinished review from exactly where you stopped.
12. Archive completed PR reviews.
13. Detect whether a PR has received new commits since the last review.
14. Display PR metadata, including additions, deletions, changed files, and commits.
15. Support multiple GitHub repositories.
B. Business understanding and PR analysis
16. Generate a business-oriented explanation of what the PR is solving.
17. Explain the problem that existed before the PR.
18. Explain the expected behavior after the PR.
19. Identify the business requirements addressed by the PR.
20. Summarize the PR description in simple language.
21. Identify the main business entities involved.
22. Explain the user journey or system workflow affected by the PR.
23. Identify the entry point of the business flow.
24. Generate an end-to-end execution flow diagram.
25. Explain how different components interact with each other.
26. Identify external services and third-party integrations involved.
27. Identify assumptions made by the implementation.
28. Highlight requirements that appear missing or ambiguous.
29. Identify potential business scenarios that the implementation might not handle.
30. Allow follow-up conversations about the business logic.
C. Intelligent file review ordering
31. Generate a recommended file-review sequence.
32. Explain why each file should be reviewed at its particular position.
33. Group files by architectural responsibility.
34. Identify business logic files as high-priority review targets.
35. Identify controllers, handlers, and API entry points.
36. Identify services and domain logic.
37. Identify repositories and database interactions.
38. Identify third-party integrations.
39. Identify configuration, infrastructure, and deployment changes.
40. Identify DTOs, models, entities, and schemas.
41. Identify tests and their corresponding implementation files.
42. Detect dependencies between changed files.
43. Suggest the execution flow across files.
44. Display a visual dependency graph between changed files.
45. Allow manual reordering of the suggested review sequence.
46. Track which files have already been reviewed.
47. Display review progress by file and overall PR.
48. Allow reviewers to mark files as Reviewed, Needs Attention, or Skipped.
D. Intelligent code review guidance
49. Identify important functions and methods inside every changed file.
50. Highlight functions that deserve extra attention.
51. Explain why a particular function is important.
52. Identify critical business logic and decision-making branches.
53. Identify complex conditions and nested logic.
54. Identify database queries that deserve additional scrutiny.
55. Identify transaction boundaries and concurrency-sensitive code.
56. Highlight error handling and exception propagation.
57. Identify authorization and permission checks.
58. Identify potential security vulnerabilities.
59. Identify performance-sensitive code.
60. Identify backward compatibility risks.
61. Identify potential race conditions.
62. Identify edge cases that may have been overlooked.
63. Identify potential regression areas.
64. Identify suspicious changes that are not covered by tests.
65. Suggest specific questions the human reviewer should ask.
66. Provide a risk score for each file and important function.
67. Display inline AI annotations alongside relevant code sections.
E. GitHub-like diff viewer
68. Display the complete PR diff in a GitHub-like interface.
69. Support side-by-side diff viewing.
70. Support unified diff viewing.
71. Display syntax-highlighted code.
72. Display line numbers for both old and new versions.
73. Display additions, deletions, and unchanged lines.
74. Collapse and expand unchanged code blocks.
75. Navigate between changed files.
76. Search for functions, variables, and text across the PR.
77. Display file-level change statistics.
78. Display the original and modified code context.
79. Highlight AI-identified important lines.
80. Support keyboard shortcuts for navigating files and changes.
81. Allow selecting individual lines or blocks of code.
82. Display file review status directly inside the diff viewer.
F. AI discussion and investigation assistant
83. Integrate with locally installed Claude CLI.
84. Integrate with locally installed GitHub Copilot CLI.
85. Allow selecting a code block and asking AI questions about it.
86. Send selected code with surrounding context to the AI agent.
87. Allow discussions about complete functions.
88. Allow discussions about entire files.
89. Allow discussions about the complete PR.
90. Provide clear explanations of complicated implementations.
91. Explain unfamiliar functions and dependencies.
92. Explain how a particular function interacts with other components.
93. Allow follow-up questions while preserving discussion context.
94. Maintain separate discussion threads for different files or code sections.
95. Allow switching between Claude and Copilot.
96. Allow comparing responses from multiple AI agents.
97. Allow AI to investigate references outside the changed files.
98. Allow AI to inspect the repository's existing implementation.
99. Allow AI to inspect tests related to the selected code.
100. Ask AI to identify potential bugs in selected code.
101. Ask AI to challenge the implementation with edge cases.
102. Ask AI to explain why a particular implementation might be problematic.
103. Maintain conversation history for every PR review.
104. Allow AI to suggest additional files that should be investigated.
G. Inline comments and GitHub integration
105. Select individual lines or blocks and create review comments.
106. Write comments in a rich-text editor.
107. Preview comments before submission.
108. Attach comments to the correct GitHub file and line range.
109. Post individual comments directly to GitHub.
110. Create review threads associated with specific code changes.
111. Reply to existing GitHub review comments.
112. Resolve conversations when appropriate.
113. Ask AI to draft a review comment based on the selected code.
114. Ask AI to improve the clarity and tone of a comment.
115. Save comments as drafts without posting them.
116. Display existing PR review comments inside the application.
117. Synchronize comments with GitHub.
118. Display whether a comment has been successfully posted.
119. Prevent accidental duplicate comment submissions.
120. Allow editing or deleting comments where GitHub permissions permit.
H. Final review and approval
121. Generate a consolidated summary of the review.
122. Display all identified concerns and potential bugs.
123. Display unresolved review comments.
124. Display files that have not yet been reviewed.
125. Display AI-generated warnings requiring human verification.
126. Allow the reviewer to add an overall PR review comment.
127. Submit an Approve review.
128. Submit a Request Changes review.
129. Submit a Comment-only review.
130. Require explicit human confirmation before submitting a review decision.
131. Synchronize the final review status with GitHub.
132. Mark the local review ticket as Completed after successful submission.
133. Preserve the complete review history after completion.
I. AI usage and cost tracking
134. Track Copilot usage per PR review ticket.
135. Track Claude token consumption per PR review ticket.
136. Track Claude input tokens.
137. Track Claude output tokens.
138. Track cached tokens where available.
139. Track estimated AI costs per PR.
140. Display AI usage separately for each agent.
141. Display cumulative AI usage across all PRs.
142. Display usage by individual review session.
143. Track the number of AI requests per ticket.
144. Display which files or tasks consumed the most AI resources.
145. Export AI usage reports.
146. Display usage limits or available quota when the underlying CLI exposes them.
147. Distinguish actual reported costs from estimated costs.
J. Time and productivity tracking
148. Record the time when a PR review starts.
149. Display elapsed review time for each ticket.
150. Track active review time separately from paused time.
151. Track time spent understanding business requirements.
152. Track time spent reviewing individual files.
153. Track time spent discussing with AI.
154. Track time spent writing review comments.
155. Display total review completion time.
156. Compare review duration across PRs.
157. Display average time spent per file.
158. Generate personal review productivity reports.
K. Dashboard and analytics
159. Display all active PR review tickets on a dashboard.
160. Show urgent and high-priority PRs separately.
161. Display the number of completed and pending reviews.
162. Display currently active review sessions.
163. Show total AI consumption across all tickets.
164. Show total review time across all tickets.
165. Display review activity over time.
166. Display the most frequently reviewed repositories.
167. Track personal review throughput.
168. Display historical review decisions.
L. Local environment and system management
169. Run the application entirely on localhost.
170. Detect installed Claude CLI.
171. Detect installed GitHub Copilot CLI.
172. Verify CLI authentication status.
173. Allow configuring which AI agent is used by default.
174. Allow configuring models when supported by the installed CLI.
175. Allow configuring repository paths.
176. Clone repositories or reuse existing local repositories.
177. Fetch the latest PR branch and base branch.
178. Maintain isolated working directories for different PRs.
179. Prevent one PR's checkout from interfering with another PR.
180. Manage GitHub authentication securely.
181. Persist review tickets and conversation history locally.
182. Recover unfinished reviews after application restarts.
183. Display agent execution status and errors.
184. Allow cancellation of running AI tasks.
185. Maintain application logs for troubleshooting.
M. Security and reliability
186. Store GitHub credentials securely.
187. Never expose API tokens to the browser.
188. Restrict the local application to authorized local clients.
189. Require confirmation before destructive Git operations.
190. Prevent AI agents from pushing commits or modifying branches without permission.
191. Keep AI review operations read-only by default.
192. Maintain an audit log of GitHub actions.
193. Handle GitHub API rate limits.
194. Handle network failures and retry recoverable requests.
195. Handle interrupted AI CLI processes.
196. Detect stale PR data before submitting comments or approvals.
197. Prevent comments from being attached to outdated diff positions.
198. Preserve local data through application upgrades.

2. The proposed review experience
I think the most important part of ReviewPilot is the actual review journey.

Rather than throwing 100 changed files at you, the application should guide you through a structured process.
ReviewPilot — Review journey
1. Understand the business
   
   What problem are we solving? Why does this change exist? What should happen?
2. Understand the architecture
   
   How does the request travel through the system? Which components are involved?
3. Follow the execution flow
   
   Controller → Service → Domain Logic → Repository → Database / Third Party.
4. Review files in recommended order
   
   Start with the most important business logic, then move through supporting components.
5. Investigate critical code
   
   Inspect important functions, edge cases, error handling, security, and performance.
6. Discuss with AI
   
   Select code, ask questions, challenge assumptions, and investigate suspicious behavior.
7. Write review comments
   
   Comment on exact lines, discuss findings, and post directly to GitHub.
8. Submit final review
   
   Approve, Request Changes, or Comment. Finish and archive the review.

3. Additional features I strongly recommend
These are some features that could make the product significantly more powerful.
Feature	Why it matters
PR context memory	Remember previous reviews and architectural decisions for the same repository.
Repository knowledge base	Understand existing architecture, conventions, and common patterns.
Base branch comparison	Understand how the changed implementation differs from existing behavior.
Call hierarchy	See which functions call the selected function and what it calls.
Test coverage mapping	Connect changed business logic to existing tests.
Requirement-to-code mapping	Map individual business requirements to implementation files and functions.
Risk-based review ordering	Prioritize code by potential business impact, not just file type.
Cross-PR awareness	Identify whether another open PR changes the same functionality.
Review checklist	Maintain a checklist of areas that must be investigated before approval.
Personal review preferences	Learn which areas you usually inspect carefully and how you prefer to review.
AI verification	Ask another agent to challenge the first agent's findings.
Finding classification	Separate actual bugs, possible bugs, design concerns, and suggestions.
Evidence-backed findings	Every AI finding should reference the exact code and explain its reasoning.
Review notes	Maintain private notes that never get posted to GitHub.
Review snapshots	Preserve the exact diff version that was reviewed.

4. A few architectural considerations
There are some important implementation details we should keep in mind before designing the system.

1. Local-first architecture

The browser should be only the UI. A local backend should manage GitHub API calls, Git operations, CLI processes, databases, and AI orchestration.

2. AI agents should be subprocess integrations

Claude CLI and Copilot CLI should be invoked by the backend. We should not expose their execution or credentials directly to the browser.

3. Diff versions must be tracked

GitHub line comments are position-sensitive. If the PR changes after you start reviewing, the application must detect the new diff and avoid posting comments against outdated positions.

4. AI findings must be explainable

An AI-generated warning should identify the exact file, function, and relevant code lines, along with the reason for its recommendation. Never blindly trust its risk scores.

5. Review history must survive PR completion

Even after a PR is merged or closed, your investigation notes, AI conversations, token usage, and review history should remain available.
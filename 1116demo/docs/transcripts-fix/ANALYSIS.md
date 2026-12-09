# Gaokao 场 · 八位辩手论证分析（B 线 am12）

> 输入：整理后的 8 篇发言（`docs/transcripts-fix/*.txt`）。模型 deepseek-chat，am12-v1，12 步全部跑通。

## OG1 · 正方一辩 · 立论

- 词数 640｜B 线 58.5s / 27 次调用｜降级 否｜失败步骤 无
- **立场/主结论**：The current university admission system cannot fully achieve the goal of selecting students who are better prepared for university.

**主要论点**
- The current university admission system cannot reflect the abilities that universities require, so the current university admission system cannot tell universities whether students are prepared for university.
- The score-oriented education system puts too much pressure on students and can harm students' mental wellness.
- Students have unequal access to information and teaching resources, so the current university admission system cannot serve its purpose of selecting students fairly, identifying students' potential, and preparing students for the future.
- The current university admission system gives universities incomplete information and encourages students to focus heavily on a single score, whereas our proposed model gives universities better information and gives students a reason to develop abilities that actually matter at university.

**机制**
- Universities need students to apply knowledge to real-life situations and to solve problems, but the Gaokao only measures abilities through written exams and sometimes cannot show the abilities that students need at university.
- The same mismatch between exam scores and required abilities can happen in other fields of study too.
- In the AI era, AI can already provide standard answers, so what matters is that students can think independently and apply their knowledge to real problems.
- Among the three problems with the current university admission system, the most important problem is that the Gaokao cannot provide universities with enough information about whether students are prepared for their university courses.

**影响**
- Some English majors have high written exam scores but weak listening and speaking skills; these students struggle to understand and express ideas when teachers speak English, remain silent in class, cannot fully participate in discussions, and miss opportunities to practice and improve their skills, and teachers spend time helping these students catch up instead of advancing the course, so such students may graduate without fully developing the skills that their degrees are supposed to provide.
- By adding relevant ability assessments, universities can get more information and therefore make better admission decisions and better student-program matching, and students can be better prepared for their university courses.
- If students know that universities will look for practical skills, students will have a reason to develop practical skills in high school instead of focusing only on the written Gaokao score.

**缺口 / 没被论证的前提**
- 信息不完整链条中，组件10、11、15仅作为对claim 3的补充支持，未展开到具体群体受益/受损，故无impact。
- 心理健康压力（claim 13）与资源不平等（claim 14）为光杆claim，原文仅并列提出，未展开mechanism或impact。
- 改革方案对比链条中，组件21、23为对反对意见的回应，未直接导向impact，故对应路径不完整。
- 组件1为修辞性设问，未纳入正式链条。

## OO1 · 反方一辩 · 立论

- 词数 1074｜B 线 65.21s / 15 次调用｜降级 是｜失败步骤 [11]
- **立场/主结论**：The debate motion is very unbalanced from the outset because the government has a very low burden in choosing which reform the government wants to carry out.

**主要论点**
- The opposition must prove three burdens in order to win this debate: first, the opposition must prove why the reform is not feasible; second, the opposition must prove why the reform is not necessary; and third, the opposition must prove what the likely trend of the reform is and why that trend will be bad.
- Reform is top-down: the government makes changes and everyone else must make changes accordingly. Therefore, the feasibility of reform will be relatively low.
- The opposition proves why the status quo is good enough because, for example, even if the current government system is not perfect, the current government system has proven to be already suitable under the status quo. The status quo is the least unjust way of facing inequality because the status quo focuses only on academic scores. Students do not have to attend classes outside school in order to be admitted to a university, which is already seen in, for example, U.S. school admissions.

**机制**
- Even though the government has the authority to characterize the reform model, the government cannot be as creative as the government wants when defining what the reform will look like; the government still has to defend why the government has the incentive and the capability to carry out the reform in the manner that the government characterizes for itself. Otherwise, the entire reform plan will exist in a vacuum and will be merely utopian.
- Because China has a very large population and a very complicated system, when there is a small change, a huge number of people must change accordingly: the Ministry of Education must change policies, school administrations must change textbooks and curricula, students must change accordingly, tutoring institutions must change, and school administration processes must change as well. This means the reform process will be very long; the reform will take a lot of time, money, manpower, and resources, and all of these will create a high transition cost.

**影响**
- Students will be more stressed under the proposed reform because students have spent time preparing for one set of tests that had not been reformed initially, and then the school changes the whole system, so students must prepare for a new set of systems. Under the status quo, the stress of getting high scores will remain the same; under the proposed reform, students face additional stress because students must, for example, learn journalism skills and learn speaking skills—which, according to the opposition's later argument, will be a very bad thing for students themselves; the additional stress will be really bad.
- If the reform is carried out as a trial—for example, if Shanghai implements the reform first—then the trial reform will probably be unfair to other regions because students in the same year will be admitted to university under the same score system, so the trial reform is unfair to students in other regions. If the reform is a full reform—for example, if all of China changes the system—then the full reform will be unfair to the next year's students because those students also spend all their time preparing for the current test, and then the government suddenly changes the test, so those students will have to start over and prepare for a new set of rules to which those students must adapt. Even if the reform is done well and done gradually, the first cohort of students that experiences the reform will be like lab subjects because those first students will face a lot of uncertainty and a lot of confusion. Uncertainty and confusion are the last things that anxious students want because anxious students already have enough stress trying to prepare for the gaokao, which is a very complicated and competitive examination; anxious students also have additional stress preparing for new reform models that the government tries to impose on those students.
- The biggest problem that the reform brings is inequality. Rich schools and rich people can adapt faster because rich schools and rich people have a lot of resources. Rich schools and rich people can, for example, afford tutors. Rich schools and rich people can have a lot of people trying to help rich schools and rich people adapt to the new reform. In poor schools and rural areas, students only know what the textbooks look like. Students in poor schools and rural areas do not have the ability to change very quickly because teachers in poor schools and rural areas also do not know what the reform will look like. Students in poor schools and rural areas have the least resources and will simply be excluded from the gaokao system, which is principally wrong because the gaokao system is supposed to be the most unified and the most standardized system—a system that does not look at how rich a student is, how poor a student is, how many skills a student has, or how many tutors a student can get from the very start. Inequality is a very big problem on the opposition side because on the opposition side, rich people can get tutors to predict what the reform will be like next year. On the proposition side, poor people do not have the ability to predict what the reform will be like next year.
- Even if the reform is beneficial, the benefits of the reform are not enough to outweigh the harms of the reform. Students will still be more stressed under the proposed reform, and therefore stability should be the most important thing for students among the stakeholders.

**缺口 / 没被论证的前提**
- 反对三项举证责任链（6→3→1）缺 impact：组件6是举证责任框架，组件3是元层面约束，均未落到具体群体受益/受损。
- 自上而下改革可行性低链（10→12→6→1）缺 impact：组件12提到高转型成本，但未明确说明哪个群体因此受损。
- 现状足够好链（28→6→1）缺 impact：组件28论证现状不公程度最低，但未明确落到具体群体受益/受损。
- 组件6是光杆 claim：它作为反对三项举证责任的框架，被多个 mechanism 支撑，但自身未直接落到 impact，且其支撑主结论的方式是元层面的。

## OG2 · 正方二辩 · 反驳

- 词数 658｜B 线 46.58s / 17 次调用｜降级 否｜失败步骤 无
- **立场/主结论**：Students should be assessed mainly by their Gaokao score, but the Gaokao should add components such as speaking and listening tests to the English test and hands-on experiments or conceptual interviews to the chemistry test.

**主要论点**
- The proposed changes to the Gaokao are not a new Gaokao system; they are small reforms to the existing Gaokao system.
- More equality-oriented policies, such as the double reduction policy, may be released to reduce the gap between rich and poor students. China already has low score lines for students from remote areas and a policy called yu-ke-chen-shu for students from ethnic minorities, which help disadvantaged students enter school, and the double reduction policy has effectively cut a lot of public tutoring.
- Health and physical and mental well-being must be the top priority in Gaokao reform and are more fundamental than other concerns such as ecology.
- As long as the final total Gaokao score decides everything, every form of assessment will be directed toward getting a higher score. Many students choose their subjects because they can get a higher score in those subjects or because choosing abundant physics and chemistry gives them more choices, not because they like those subjects. Therefore, universities cannot know who truly understands a subject or who truly likes a subject, and universities cannot select the talents that universities really need.

**机制**
- The Gaokao score should remain the primary basis for assessing students, and the proposed additions (speaking/listening tests, hands-on experiments, conceptual interviews) are compatible with and can be incorporated into a score-based Gaokao system.
- Adding low-weight, fine-grained components to the Gaokao will not undermine the primary role of the total score in determining student assessment and university admission.
- The specific proposed additions (speaking and listening tests for English, hands-on experiments or conceptual interviews for chemistry) are examples of the 'low-weight or small fine-grained tasks' that will produce the claimed benefits for subject choice and university talent identification.

**影响**
- The current Gaokao is a single high-stakes exam: if a student does poorly on the Gaokao, all of that student's previous efforts do not matter. This high-stakes nature causes students to sacrifice sleep, have irregular diets, neglect hobbies, and strain relationships with their parents in order to achieve a higher Gaokao grade, and students may even fear becoming sick because they are afraid they will not catch up with their lessons at school. Some students commit suicide or quit school because they suffer from depression. Therefore, the current Gaokao system carries too much for students.
- Adding low-weight or small fine-grained tasks to the Gaokao will make students consider more before choosing their subjects, help universities discover students who truly understand the subject, and thus help universities find students who genuinely like the subject and have true ability in it.

**缺口 / 没被论证的前提**
- 改革性质链：claim 1 攻击 position 3，但该链没有 impact，因为原文未分析任何群体因‘改革不是新系统’而受益或受损。
- 公平政策链：claim 4 直接支持 position 3，但原文未明确说明这些公平政策使哪个群体受益（仅暗示弱势学生），因此未标 impact。
- 健康优先链：claim 10 同时承担 claim 和 impact 角色，原文明确描述学生身心受损，故标为 impact。
- 人才选拔链：claim 15 攻击 position 3，但 claim 18 又支持 position 3；原文明确大学受益，故 claim 18 标为 impact。

## OO2 · 反方二辩 · 反驳

- 词数 481｜B 线 33.36s / 12 次调用｜降级 否｜失败步骤 无
- **立场/主结论**：A totally new system does not need to be applied to the Gaokao; instead, the Gaokao test itself should be reformed, for example by adding more real-life questions to the papers, because the existing test system can give students the ability to apply their knowledge to reality; therefore the existing Gaokao should be preserved and reformed internally.

**主要论点**
- The government's proposed free subject choice policy is completely opposed to the government's proposed small grading system.
- Free subject choice should be totally reformed rather than granting students unlimited freedom in choosing subjects: before 2015, fewer than 20% of students in Shanghai chose physics, and such low uptake of physics cannot meet a country's development needs, especially China's goals in advanced technology; from the standpoint of national development strategy, enough basic technology practitioners should be ensured.
- The government's view that universities need students who really like and really want to study their field is too realistic, because most students need a longer process to find what they are truly passionate about.

**机制**
- Reforming the Gaokao test itself (e.g., adding more real-life questions) is a feasible alternative to applying a totally new system, and such internal reform can achieve the desired educational goals without the risks of a new system.
- The problems of the current Gaokao system (including any failure to develop students' ability to apply knowledge to reality) can be addressed through internal reform of the test rather than by replacing the system.
- Preserving and internally reforming the existing Gaokao is preferable to adding an extra system, because the equality and opportunity benefits of the current system would be undermined by adding a new system.

**影响**
- The proposed new small grading system may not relieve students of high pressure; if this new grading system is incorporated into the student selection system, students will need to expend more extra effort, and students' mental pressure may worsen.
- The current Gaokao system indeed faces many problems, but these problems arise from the various ways the system ensures equality; many students and families with an impoverished background depend on the Gaokao system to change their fate and trust that the country still offers everyone a rather clear opportunity, and if an extra system is added, disadvantaged students may feel totally left behind because they do not have enough resources to catch up.

**缺口 / 没被论证的前提**
- 链「内部改革可行性」缺 impact：13、14 只说明内部改革可行，未落到具体群体受益/受损。
- 链「政策一致性」缺 impact：3 只指出政策矛盾，未落到具体群体受益/受损。
- 链「国家发展战略」缺 impact：4 提到国家发展需求，但未明确群体受益/受损，且与主结论 7 的关联较弱。
- 链「学生兴趣发展」缺 impact：9 只反驳对方观点，未落到具体群体受益/受损。

## CG1 · 正方 extension

- 词数 619｜B 线 49.99s / 19 次调用｜降级 否｜失败步骤 无
- **立场/主结论**：The Gaokao must be reformed in other ways, and a model must be put forward that could improve the current Gaokao situation.

**主要论点**
- The Gaokao may be the most equal system currently conceivable, but it is still not equal enough because it causes a lot of problems.
- The health problems caused by the Gaokao and the structure it brings along are irreversible for the students affected.

**机制**
- The Gaokao is designed so that universities and society as a whole can identify people who are talented and capable enough to receive higher education, who are then sent into society and intended for longer-term development.
- The current Gaokao system has been emphasizing national and country development, and emphasizing how to select people who are suitable to enter the national plan and pursue majors that the country really needs.
- Is the Gaokao system really fair enough for everyone?
- The first problem concerns how universities select people.

**影响**
- Beijing and Shanghai have more admission quotas and better resources with simpler tests, while students in Shandong and similar provinces face lower chances and greater difficulties; this regional inequality cannot be totally eliminated even if the current Gaokao system is working.
- Plenty of students lack time even to go to the toilet and are left with digestion and stomach diseases, back pain, and sore throat that appear much earlier than before; these problems at a very young age cause lifelong, long-lasting harm.
- Anxiety and depression, which used to occur only in extreme situations, now appear in really young children, who have to worry about their future—whether they can find a job or a major that even fits the country's plan.
- Every child who is pursuing their education and signing up for a major has a life and a plan for themselves, and not everybody has to become part of this national plan; as long as students are choosing for the Gaokao, they are learning that this is for national development, instead of all students having to choose physics and science or otherwise they will not be admitted to this university.

**缺口 / 没被论证的前提**
- 「不平等与健康问题」链（claim 4）没有独立的 impact 组件；其内容由子链「区域不平等」和「学生健康」的 impact 支撑，但 claim 4 本身未直接落到具体群体。
- 「改革模型」链（mechanism 20、21、22）没有 claim 和 impact，属于光杆机制链，仅指向 position 5。
- claim 18 是光杆 claim：无 mechanism 支撑，也无 impact 组件，但原文中已包含对学生的利益分析（学生有自己的人生规划），故标为 impact 并保留为单节点链。
- claim 7 同时被标为 claim 和 impact：作为区域不平等的核心判断，其原文包含对山东等省份学生的明确受损分析，故在 impact 列表中重复出现以保留 stakeholder 信息。

## CO1 · 反方 extension

- 词数 239｜B 线 33.1s / 14 次调用｜降级 是｜失败步骤 [11]
- **立场/主结论**：Examinations remain the most equal method of evaluation because examinations have proven effective over the course of history.

**主要论点**
- The proposed reform will introduce multiple opportunities to take examinations, as exemplified by Shanghai's spring examination, in which students have two chances to take an English test and can choose the better of the two scores; this reform completely changes the current situation in which a single examination determines a student's entire life.
- The proposed reform will also introduce health criteria into final examinations: if students are assessed as having especially low health insurance, then points should be deducted from those students' scores. This does not mean that students need to be extremely healthy; rather, the reform wants students to at least start from their own goals and to take responsibility for their own health in their lives.

**机制**
- A single examination's outcome can be heavily influenced by arbitrary factors such as a student's emotional state or the weather on the day of the examination.
- Multiple examination chances do not introduce more inequality, because multiple examination chances still test students in a fair way; multiple examination chances merely give students more opportunities.

**影响**
- A second chance or multiple chances to take an examination allow students more opportunities to attempt the examination, prevent a single simple mistake from ruining a student's whole life and thereby triggering a downward spiral, and relieve some of the stress and pressure placed on students.

**缺口 / 没被论证的前提**
- 健康标准链（claim 12）缺少 mechanism 和 impact，原文未说明扣分如何使特定群体受益或受损，属于光杆 claim。
- 多次考试机会链中，claim 3 同时被 mechanism 7 和 8 支持，但 8 主要回应不平等质疑，未直接导向 impact；impact 由 7 承担。
- position 1 被多个组件支持，但本身不是 claim_line 的一部分。

## CG2 · 正方总结

- 词数 347｜B 线 29.84s / 14 次调用｜降级 否｜失败步骤 无
- **立场/主结论**：The Gaokao system needs to change, and more reforms to the Gaokao system should be requested.

**主要论点**
- The current test standard is impractical because it fails to test students fairly and specifically in the AI era, fails to help students see future jobs, and fails to provide practical material resources that are beneficial to students.
- The development of China actually requires new talented people.
- Adding more chances to the Gaokao system will alleviate pressure on students and give students more opportunities.
- The Gaokao's procedural fairness is already being eroded, as shown by the inequality between students in developed areas and students in developing areas.
- To talk about feasibility means to talk about the sacrifice of time, the sacrifice of resources, and the sacrifice of people.

**缺口 / 没被论证的前提**
- 所有链条均缺 impact：原文未明确说明任何群体在改革后具体受益或受损（如学生、家长、贫困地区学生等），仅有‘alleviate pressure’‘give them more chances’等模糊表述，未达到 impact 判定标准。
- claim 5（国家人才需求）为光杆 claim：无 mechanism 支撑，也无 impact 落脚。
- claim 14（可行性定义）为光杆 claim：无 mechanism 支撑，也无 impact 落脚；且其与 claim 6 的支持关系方向存疑（定义性前提通常不直接支持具体因果判断）。
- claim 1、6、11 均直接支持 position，但缺少中间 mechanism 解释‘如何’导致改革需求，链条过短。

## CO2 · 反方总结

- 词数 469｜B 线 45.4s / 21 次调用｜降级 否｜失败步骤 无
- **立场/主结论**：The main purpose of the Gaokao is to serve as a selection mechanism that distributes limited opportunities among the many students in China, based on China's national conditions; because there are limited opportunities and many students, China requires a relatively constant, manageable, and most importantly fair way to distribute those opportunities.

**主要论点**
- The government assumes that universities want to select students who are very capable and suitable for college life.
- We have confused the purpose of education with the mechanism of selection: education is for knowledge and critical thinking, but the Gaokao is only a selection mechanism, and Chinese high schools are now largely structured around standard examinations.

**机制**
- A selection mechanism is the appropriate way to distribute limited educational opportunities among many students under China's national conditions.
- Fairness in distributing limited opportunities requires a relatively constant and manageable method.

**影响**
- The Gaokao might be the only way for a girl from a village to change her fate.
- Some students may not have known what AI is before attending university; if students lack prior exposure to AI, how can those students change their lives?
- There is little relevance between small tests or interviews and the health problem; adding small tests may even worsen students' health or mental health and anxiety, because students would have to prepare not only for tests and examinations but also for oral presentations.
- There is no very fair source that teachers can provide to their students, and students from rich families and rich areas may have more chances to be provided with private interviewer coaches.

**缺口 / 没被论证的前提**
- 选拔目的链（4→19→1）缺 impact：原文仅说明大学需要选拔有能力的学生，未明确哪个群体因此受益或受损。
- 教育目的混淆链（11→1）缺 impact：原文指出教育目的与选拔机制被混淆，但未落到具体群体利益。
- 组件4、6、8、11、14、16、18 均为攻击主结论的独立 claim，各自构成一条攻击链；其中6与14同属资源差距线但为并列独立论证。
- 组件5同时被标为 premise 与 impact：在公平流动链中它既是支撑主结论的论据，也是原文中唯一明确点出农村女孩受益的 impact 句。

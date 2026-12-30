# Explain it yourself

Practise these until you can say them without reading.

**What does it do?**
It tells a small business whether to leave its fixed electricity price for one that changes every 15 minutes.

**Where do the prices come from?**
A public archive of EKZ prices. The program downloads it and stores each quarter-hour as one row in a database.

**How does the optimiser work?**
A day has 96 quarter-hours. For every job, it looks at every allowed start time. It then picks the combination with the lowest cost, with two rules: every job runs once, and one machine does one job at a time. This method is called mixed-integer linear programming.

**How do you know it's right?**
A test compares it with trying every possible combination, and the costs match.

**What did you find?**
The bakery saves about 5% without changing anything, because it bakes at night. The restaurant and launderette pay more.

**What surprised you?**
Moving the bakery's jobs adds only about CHF 28 over 53 days. That is about 60 centimes per working day, so it may not be worth starting work 45 minutes earlier.

**What is the weakest part?**
The businesses are assumed examples and the prices cover only 53 winter days.

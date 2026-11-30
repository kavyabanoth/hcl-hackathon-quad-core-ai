import sys, os
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from answer import answer
for q in ["What was Infosys attrition?",
          "What was TCS operating margin?",
          "How many times did the Infosys board meet?",
          "What will TCS share price be next year?",
          "Who is the CEO of Wipro?"]:
    print(q, "->", answer(q), "\n")


from app.agents.router import route_conversation


def test_router():

    test_messages = [
        {
            "message": "Can you check my invoice payment status?",
            "expected": "billing"
        },
        {
            "message": "My website is showing a 502 server error.",
            "expected": "technical"
        },
        {
            "message": "I want to upgrade to a better hosting plan.",
            "expected": "sales"
        },
        {
            "message": "I want to speak to a human support executive.",
            "expected": "human"
        }
    ]

    print("\n========== ROUTER TESTS ==========\n")

    passed = 0

    for index, case in enumerate(test_messages, start=1):

        decision = route_conversation(
            message=case["message"]
        )

        success = decision.target_agent == case["expected"]

        if success:
            passed += 1

        print(f"Test {index}")
        print("Message:", case["message"])
        print("Expected:", case["expected"])
        print("Predicted:", decision.target_agent)
        print("Intent:", decision.intent)
        print("Confidence:", decision.confidence)
        print("Priority:", decision.priority)
        print("Result:", "PASS" if success else "FAIL")
        print("-" * 45)

    print(f"\nAccuracy: {passed}/{len(test_messages)}")
    print("==================================")

    return passed == len(test_messages)


if __name__ == "__main__":
    test_router()

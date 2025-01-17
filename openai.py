import openai

def execute_openai_query(query):
    openai.api_key = "YOUR_OPENAI_API_KEY"  # استبدل بمفتاح OpenAI الخاص بك
    try:
        response = openai.Completion.create(
            engine="text-davinci-003",
            prompt=query,
            max_tokens=150
        )
        return response.choices[0].text.strip()
    except Exception as e:
        return f"حدث خطأ أثناء البحث: {e}"

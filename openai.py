import openai

# إعداد API key
openai.api_key = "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"

def search_with_openai(query):
    response = openai.ChatCompletion.create(
        model="gpt-3.5-turbo",
        messages=[
            {"role": "system", "content": "You are a helpful assistant."},
            {"role": "user", "content": query}
        ]
    )
    return response['choices'][0]['message']['content']

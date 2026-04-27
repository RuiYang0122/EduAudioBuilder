import os

from openai import OpenAI


def main() -> None:
    # 方舟 API Key（与官方示例一致）
    api_key = os.getenv("ARK_API_KEY")
    client = OpenAI(
        base_url="https://ark.cn-beijing.volces.com/api/v3",
        api_key=api_key,
    )

    response = client.responses.create(
        model="doubao-seed-2-0-lite-260215",
        input=[
            {
                "role": "user",
                "content": [
                    {
                        "type": "input_image",
                        "image_url": "https://ark-project.tos-cn-beijing.volces.com/doc_image/ark_demo_img_1.png",
                    },
                    {
                        "type": "input_text",
                        "text": "你看见了什么？",
                    },
                ],
            }
        ],
    )
    print(response)


if __name__ == "__main__":
    main()


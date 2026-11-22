import torch
from transformers import AutoModelForCausalLM, AutoTokenizer
from peft import PeftModel
import os
from huggingface_hub import login

HF_TOKEN = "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"
login(HF_TOKEN)

BASE_MODEL = "Qwen/Qwen2.5-Coder-1.5B-Instruct"
LORA_REPO = "Pavel8k61/qwen-coder-team"

class CodeGenerator:
    def __init__(self):
        print("Загрузка базовой модели (3.1 ГБ, первый раз скачивается с HF)...", flush=True)
        self.tokenizer = AutoTokenizer.from_pretrained(BASE_MODEL, token=HF_TOKEN)

        self.base_model = AutoModelForCausalLM.from_pretrained(
            BASE_MODEL,
            dtype=torch.float16 if torch.cuda.is_available() else torch.float32,
            device_map="auto",
            token=HF_TOKEN
        )

        print("Загрузка ваших LoRA-адаптеров...", flush=True)
        self.model = PeftModel.from_pretrained(self.base_model, LORA_REPO, token=HF_TOKEN)
        self.model.eval()
        print("✅ Модель успешно загружена и готова к работе!", flush=True)

    def generate(self, user_prompt: str) -> str:
        messages = [
            {"role": "system",
             "content": "You are an expert programming assistant proficient in multiple programming languages."},
            {"role": "user", "content": user_prompt}
        ]

        # Токенизируем
        inputs = self.tokenizer.apply_chat_template(
            messages,
            tokenize=True,
            add_generation_prompt=True,
            return_dict=True,
            return_tensors="pt"
        ).to(self.model.device)

        with torch.no_grad():
            outputs = self.model.generate(
                **inputs,  # 👈 ЗДЕСЬ БЫЛА ОШИБКА: обязательно со звёздочками (**inputs)
                max_new_tokens=512,
                temperature=0.6,
                do_sample=True,  # Включаем для генерации с температурой
                pad_token_id=self.tokenizer.eos_token_id
            )

        # 👈 И ЗДЕСЬ: обращаемся к ["input_ids"], чтобы узнать длину вопроса
        prompt_len = inputs["input_ids"].shape[1]
        response_tokens = outputs[0][prompt_len:]

        return self.tokenizer.decode(response_tokens, skip_special_tokens=True)


# Простой тест (будет работать при прямом запуске файла)
if __name__ == "__main__":
    bot = CodeGenerator()
    print(bot.generate("Напиши функцию на Python для проверки палиндрома."))
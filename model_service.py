import torch
from transformers import AutoModelForCausalLM, AutoTokenizer
from peft import PeftModel

# Имя базовой модели и ваш репозиторий на Hugging Face
BASE_MODEL = "Qwen/Qwen2.5-Coder-1.5B-Instruct"
LORA_REPO = "Pavel8k61/qwen-coder-team"


class CodeGenerator:
    def __init__(self):
        print("Загрузка модели с Hugging Face...")
        self.tokenizer = AutoTokenizer.from_pretrained(BASE_MODEL)

        # Загружаем базовую модель
        self.base_model = AutoModelForCausalLM.from_pretrained(
            BASE_MODEL,
            torch_dtype=torch.float16 if torch.cuda.is_available() else torch.float32,
            device_map="auto"
        )
        # Навешиваем ваш дообученный LoRA-адаптер
        self.model = PeftModel.from_pretrained(self.base_model, LORA_REPO)
        self.model.eval()
        print(" Модель готова к генерации!")

    def generate(self, user_prompt: str) -> str:
        messages = [
            {"role": "system",
             "content": "You are an expert programming assistant proficient in multiple programming languages."},
            {"role": "user", "content": user_prompt}
        ]
        inputs = self.tokenizer.apply_chat_template(
            messages,
            tokenize=True,
            add_generation_prompt=True,
            return_tensors="pt"
        ).to(self.model.device)

        with torch.no_grad():
            outputs = self.model.generate(
                inputs,
                max_new_tokens=512,
                temperature=0.6,
                pad_token_id=self.tokenizer.eos_token_id
            )

        # Отрезаем промпт и возвращаем чистый ответ
        response_tokens = outputs[0][inputs.shape[1]:]
        return self.tokenizer.decode(response_tokens, skip_special_tokens=True)


# Простой тест (будет работать при прямом запуске файла)
if __name__ == "__main__":
    bot = CodeGenerator()
    print(bot.generate("Напиши функцию на Python для проверки палиндрома."))
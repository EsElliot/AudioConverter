# AudioConverter — Windows EXE builder

Этот репозиторий собирает самостоятельный `AudioConverter.exe` на Windows
через GitHub Actions. На компьютере, где запускают готовый EXE, Python,
CustomTkinter и отдельно установленный FFmpeg не требуются.

## Как получить EXE

1. Создай новый пустой репозиторий на https://github.com/new.
2. Загрузи в него все файлы и папку `.github` из этого проекта.
   Важно: файл workflow должен оказаться по пути
   `.github/workflows/build-windows.yml`.
3. Открой вкладку **Actions** в репозитории.
4. Выбери **Build AudioConverter for Windows**.
5. Нажми **Run workflow** (если сборка не стартовала автоматически после push).
6. Дождись зелёной галочки у задания `build`.
7. Внизу страницы запуска найди **Artifacts** и скачай
   `AudioConverter-Windows-x64`.
8. Распакуй ZIP — внутри будет `AudioConverter.exe`.

## Что делает сборка

- Запускается на Windows runner GitHub Actions.
- Скачивает FFmpeg Essentials для Windows.
- Устанавливает CustomTkinter и PyInstaller.
- Собирает one-file / windowed EXE с иконкой.
- Прикладывает EXE как artifact к запуску workflow.

## Важно

- GitHub Actions должен быть включён в настройках репозитория.
- Это сборка для Windows x64.
- Artifact доступен 30 дней; скачай и сохрани EXE себе.
- SmartScreen или антивирус могут показать предупреждение для нового
  неподписанного EXE. Это не означает автоматически, что файл вредоносный.
- В этом окружении невозможно запустить Windows EXE и провести полный
  Windows smoke-test. После сборки проверь запуск и реальную конвертацию
  нескольких файлов на своём ПК.

## Файлы

- `audio_converter_m3e.pyw` — исходник приложения.
- `AudioConverter.ico` — иконка приложения и EXE.
- `.github/workflows/build-windows.yml` — автоматическая сборка.

import os


class FileManagement:
    def __init__(self):
        pass

    def delete_n_files_ascending(self, folder_path, n):
        if not os.path.exists(folder_path):
            print(f"Error: 경로 '{folder_path}'가 존재하지 않습니다.")
            return

        files = [f for f in os.listdir(folder_path)
                 if os.path.isfile(os.path.join(folder_path, f))]

        files.sort()

        if n > len(files):
            print(f"Warning: 요청한 삭제 개수({n})가 전체 파일 개수({len(files)})보다 큽니다.")
            n = len(files)

        deleted_files = []
        for i in range(n):
            file_path = os.path.join(folder_path, files[i])
            try:
                os.remove(file_path)
                deleted_files.append(files[i])
                print(f"삭제됨: {files[i]}")
            except Exception as e:
                print(f"삭제 실패 ({files[i]}): {e}")

        print(f"\n총 {len(deleted_files)}개 파일이 삭제되었습니다.")
        return deleted_files
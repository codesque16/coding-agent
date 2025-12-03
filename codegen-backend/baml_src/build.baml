class CreateFile {
  tool_name "CreateFile" @description("Create a new file")
  path string @description("Path to the file")
  content string @description("Content of the file")
}

class UpdateFile {
  tool_name "UpdateFile" @description("Update an existing file")
  path string @description("Path to the file")
  content string @description("New content of the file")
}

class ReadFile {
  tool_name "ReadFile" @description("Read a file from the sandbox")
  path string @description("Path to the file")
}

class ListFiles {
  tool_name "ListFiles" @description("List files in a directory")
  path string @description("Path to the directory")
  recursive bool @description("Whether to list recursively")
  depth int @description("Maximum depth to list")
}

class DeleteFile {
  tool_name "DeleteFile" @description("Delete a file or directory")
  path string @description("Path to the file or directory")
}

class ExecuteBash {
  tool_name "ExecuteBash" @description("Execute a bash command")
  command string @description("The bash command to execute")
}

class TextResponse {
  tool_name "TextResponse" @description("Respond with conversational text")
  message string @description("The conversational response")
}

class File {
    path string
    content string
}

class Message {
    role string
    content string
}

client<llm> OpenAIClient {
  provider openai
  options {
    model gpt-4o-mini
    api_key env.OPENAI_API_KEY
  }
}

client<llm> AnthropicClient {
  provider anthropic
  options {
    model claude-3-5-sonnet-20240620
    api_key env.ANTHROPIC_API_KEY
  }
}

function EditCode(
    history: Message[], 
    feedback: string, 
    code_files: File[], 
    package_json: string,
    system_prompt: string
) -> (TextResponse | CreateFile | UpdateFile | ReadFile | ListFiles | DeleteFile | ExecuteBash)[] {
    client OpenAIClient

    prompt #"
    {{ _.role("system") }}
    
    {{ system_prompt }}

    {{ _.role("user") }}
    Given the following feedback: "{{ feedback }}"
  
    {% if code_files|length > 0 %}
    Current files in the project:
    {% for file in code_files %}
      <filepath> {{ file.path }} </filepath>
      <code>
      {{ file.content }}
      </code>
    {% endfor %}
    {% endif %}

    <package.json>
    {{ package_json }}
    </package.json>

    {{ ctx.output_format }}
    "#
}

#version 300 es
precision highp float;
precision highp int;

layout(location = 0) in vec4 vertex;
layout(location = 1) in vec3 normal;
layout(location = 2) in vec3 color;
layout(location = 3) in vec2 texCoord;
layout(location = 4) in float metalness;
layout(location = 5) in float roughness;
layout(location = 6) in vec3 tangent;
layout(location = 7) in float alpha;
uniform mat4 modelMatrix;
uniform mat3 normalMatrix;
uniform mat4 viewMatrix;
uniform mat4 projectionMatrix;
uniform mat4 lightSpaceMatrix;
uniform int normalMapEnabled;
out vec3 pointPosition;
out vec3 pointNormal;
out vec3 pointColor;
out vec2 pointTexCoord;
out float pointAlpha;
out float pointMetalness;
out float pointRoughness;
out vec3 pointTBN0;
out vec3 pointTBN1;
out vec3 pointTBN2;
out vec4 pointLightSpacePos;

void main()
{
    vec4 worldPos = modelMatrix * vertex;
    pointPosition = worldPos.xyz;
    pointNormal = normalize((modelMatrix * vec4(normal, 1.0)).xyz);
    pointColor = color;
    pointTexCoord = texCoord;
    pointAlpha = alpha;
    pointMetalness = metalness;
    pointRoughness = roughness;
    pointLightSpacePos = lightSpaceMatrix * worldPos;

    gl_Position = projectionMatrix * viewMatrix * worldPos;

    if (1 == normalMapEnabled) {
        vec3 T = normalize(normalMatrix * tangent);
        vec3 N = normalize(normalMatrix * normal);
        T = normalize(T - dot(T, N) * N);
        // a tangent twice as long marks a mirrored UV chart: the bitangent (up the
        // image) is then on the other side (see UvMapGenerator::resolveTriangleTangents)
        float handedness = dot(tangent, tangent) > 2.25 ? -1.0 : 1.0;
        vec3 B = cross(N, T) * handedness;
        pointTBN0 = T;
        pointTBN1 = B;
        pointTBN2 = N;
    }
}

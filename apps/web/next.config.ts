import type { NextConfig } from "next";

const nextConfig: NextConfig = {
  cacheComponents: true,
  partialPrefetching: true,
  // 개발 서버를 localhost 말고 127.0.0.1로 열어도 동작하게 한다.
  // 허용하지 않은 주소로 열면 개발용 스크립트가 막혀 버튼이 동작하지 않는다 (README "실행" 참고).
  allowedDevOrigins: ["127.0.0.1"],
  turbopack: {
    rules: {
      "*.css": {
        loaders: ["@tailwindcss/turbopack"],
        as: "*.css",
      },
    },
  },
  // 홈은 채팅 화면이다 (AIMO_frontend_guide.md §2.1).
  async redirects() {
    return [{ source: "/", destination: "/chat", permanent: false }];
  },
};

export default nextConfig;

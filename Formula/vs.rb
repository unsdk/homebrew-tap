class Vs < Formula
  desc "A runtime version manager inspired by vfox"
  homepage "https://github.com/unsdk/vs"
  license "MIT"
  version "0.0.2"

  livecheck do
    url :stable
    regex(/^v?(\d+(?:\.\d+)+)$/i)
    strategy :github_latest
  end

  on_macos do
    if Hardware::CPU.arm?
      url "https://github.com/unsdk/vs/releases/download/v0.0.2/vs-v0.0.2-aarch64-apple-darwin-full.tar.gz"
      sha256 "7e844ae336549d3dbfde92cbb383a55cb2e4096e8a54f0c1d0cbc26f1b788e55"
    else
      url "https://github.com/unsdk/vs/releases/download/v0.0.2/vs-v0.0.2-x86_64-apple-darwin-full.tar.gz"
      sha256 "4281e7eee63d38d35b84b450ec138b4bff69ebd815c600737b79b19803a03ce4"
    end
  end

  on_linux do
    if Hardware::CPU.arm?
      url "https://github.com/unsdk/vs/releases/download/v0.0.2/vs-v0.0.2-aarch64-unknown-linux-gnu-full.tar.gz"
      sha256 "b51ebf6ac07bbdbc50331ee770811910cd9a89b95af208aa980e8d7e3292b33a"
    else
      url "https://github.com/unsdk/vs/releases/download/v0.0.2/vs-v0.0.2-x86_64-unknown-linux-gnu-full.tar.gz"
      sha256 "8047cbf4ec36e2a971faf8627fdf775be968aa67e4b06c4e19fa58aea48981e0"
    end
  end

  def install
    bin.install "vs"
  end

  test do
    assert_match version.to_s, shell_output("#{bin}/vs --version")
  end

end
